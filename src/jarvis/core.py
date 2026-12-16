"""The Jarvis core: what every front end (MCP server, CLI) calls.

Safety rules live here, not in prompts:
- `publish` reaches only the publish instances named in the config; the agent
  never supplies a URL, address or token.
- Publishing only adds: nothing edits or deletes an existing post.
- Every publish is logged to the state folder (`published.jsonl`).
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from . import contract, registry
from .categories import Context, Provider, Publisher
from .config import Config, ProviderSpec

CHECK_TIMEOUT = 45.0  # under the 60 s many agents allow a tool call


class JarvisError(Exception):
    """An error the agent should see and can act on."""


def _describe(exc: BaseException) -> str:
    return str(exc) or type(exc).__name__


class Jarvis:
    def __init__(self, config: Config):
        self.config = config
        tz = ZoneInfo(config.timezone) if config.timezone else datetime.now().astimezone().tzinfo
        self.ctx = Context(config=config, tz=tz, state_dir=config.state_dir)
        self._providers: dict[str, Provider] = {}
        self._broken: dict[str, str] = {}
        for spec in config.providers:
            if spec.enabled:
                self._build(spec)

    # ----- providers -------------------------------------------------------

    def _build(self, spec: ProviderSpec) -> None:
        try:
            cls = registry.get(spec.type)
            if spec.category not in cls.categories:
                served = ", ".join(sorted(cls.categories))
                raise JarvisError(f"type {spec.type!r} serves {served}, not {spec.category}")
            problems = contract.validate(cls, {**spec.account, **spec.options})
            if problems:
                raise JarvisError("; ".join(problems))
            self._providers[spec.full_name] = cls(spec, self.ctx)
        except Exception as exc:  # a bad entry must not take the others down
            self._broken[spec.full_name] = _describe(exc)

    def _get(self, name: str, base: type | None = None) -> Any:
        if name in self._broken:
            raise JarvisError(f"provider {name} is broken: {self._broken[name]}")
        provider = self._providers.get(name)
        if provider is None:
            known = ", ".join(sorted(self._providers)) or "none"
            raise JarvisError(f"unknown or disabled provider {name!r} (enabled: {known})")
        if base is not None and not isinstance(provider, base):
            raise JarvisError(f"provider {name} cannot do that ({provider.category} provider)")
        return provider

    def provider(self, name: str) -> Provider:
        """An enabled, working provider instance by name, e.g. publish.blog."""
        return self._get(name)

    def providers(self, check: bool = True) -> list[dict[str, Any]]:
        statuses: dict[str, Any] = {}
        live = {n: p for n, p in self._providers.items() if n not in self._broken}
        if check and live:  # in parallel, within the timeout
            pool = ThreadPoolExecutor(max_workers=min(8, len(live)))
            futures = {pool.submit(p.check): name for name, p in live.items()}
            done, _ = wait(futures, timeout=CHECK_TIMEOUT)
            pool.shutdown(wait=False, cancel_futures=True)
            for future, name in futures.items():
                if future not in done:
                    statuses[name] = ("unreachable", "timed out")
                elif future.exception() is not None:
                    statuses[name] = ("unreachable", _describe(future.exception()))
                else:
                    statuses[name] = (future.result(), None)
        out = []
        for spec in self.config.providers:
            entry: dict[str, Any] = {
                "name": spec.full_name,
                "category": spec.category,
                "type": spec.type,
                "enabled": spec.enabled,
            }
            if not spec.enabled:
                entry["status"] = "disabled"
            elif spec.full_name in self._broken:
                entry["status"] = "broken"
                entry["error"] = self._broken[spec.full_name]
            elif spec.full_name in statuses:
                entry["status"], error = statuses[spec.full_name]
                if error:
                    entry["error"] = error
            else:
                entry["status"] = "configured"
            out.append(entry)
        return out

    def destinations(self) -> list[str]:
        return sorted(n for n, p in self._providers.items() if isinstance(p, Publisher))

    # ----- publishing --------------------------------------------------------

    def publish(
        self, destination: str, title: str, body: str, draft: bool = False
    ) -> dict[str, Any]:
        if destination not in self.destinations() and destination not in self._broken:
            known = ", ".join(self.destinations()) or "none configured"
            raise JarvisError(f"unknown destination {destination!r} (known: {known})")
        publisher: Publisher = self._get(destination, Publisher)
        if not title.strip():
            raise JarvisError("title is empty")
        if not body.strip():
            raise JarvisError("body is empty")
        try:
            result = publisher.publish(title.strip(), body.strip() + "\n", draft)
        except Exception as exc:
            raise JarvisError(f"{destination}: {_describe(exc)}") from exc
        self._log({"op": "publish", "destination": destination, "title": title, **result})
        return {"destination": destination, **result}

    def _log(self, record: dict[str, Any]) -> None:
        """Append to the publish log: what went out, where, and when."""
        self.ctx.state_dir.mkdir(parents=True, exist_ok=True)
        record = {"at": self.ctx.now().isoformat(), **record}
        with (self.ctx.state_dir / "published.jsonl").open("a") as fh:
            fh.write(json.dumps(record) + "\n")
