"""The Jarvis core: what every front end (MCP server, CLI) calls.

Safety rules live here, not in prompts:
- `publish` reaches only the publish instances named in the config; the agent
  never supplies a URL, address or token.
- Publishing only adds: nothing edits or deletes an existing post.
- Pictures on this computer that a post shows are uploaded without metadata, and
  only when all of them are readable; if one fails, nothing is posted.
- Every publish is logged to the state folder (`published.jsonl`).
"""

from __future__ import annotations

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from . import contract, images, registry
from .categories import Context, Provider, Publisher
from .config import Config, ProviderSpec

CHECK_TIMEOUT = 45.0  # under the 60 s many agents allow a tool call
# Uploads stop after this and ask to be called again, so that a slow batch can't
# outlast the agent's timeout and post after the agent has given up (and retried).
UPLOAD_BUDGET = 20.0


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
            body, uploaded = self._upload_images(publisher, body)
            result = publisher.publish(title.strip(), body.strip() + "\n", draft)
        except Exception as exc:
            raise JarvisError(f"{destination}: {_describe(exc)}") from exc
        if uploaded:
            result = {**result, "images": uploaded}
        self._log({"op": "publish", "destination": destination, "title": title, **result})
        return {"destination": destination, **result}

    def _upload_images(self, publisher: Publisher, body: str) -> tuple[str, list[dict[str, str]]]:
        """Upload the local pictures a post shows; return the body with their links."""
        found = images.local_images(body)
        if not found:
            return body, []
        publisher.check_images()
        started = time.monotonic()
        # Every picture must be readable before the first one goes out.
        files = {target: images.find_file(target) for target in found}
        pictures = {target: images.prepare(path) for target, path in files.items()}
        done = self._uploads(publisher.name)
        links: dict[str, str] = {}
        for i, (target, picture) in enumerate(pictures.items()):
            alt = found[target]
            key = hashlib.sha256(alt.encode() + b"\0" + picture.data).hexdigest()
            if key not in done:
                if time.monotonic() - started > UPLOAD_BUDGET:
                    raise JarvisError(
                        f"uploaded {i} of {len(pictures)} pictures so far and posted nothing; "
                        "call publish again with the same text to continue"
                    )
                done[key] = publisher.upload_image(picture, alt)
                record = {"destination": publisher.name, "key": key, "url": done[key]}
                self._log({**record, "file": str(files[target])}, "uploads.jsonl")
            links[target] = done[key]
        if time.monotonic() - started > UPLOAD_BUDGET + 5:
            raise JarvisError(
                "all pictures are uploaded but nothing is posted yet; "
                "call publish again with the same text to post it"
            )
        uploaded = [{"file": str(files[t]), "url": url} for t, url in links.items()]
        return images.replace(body, links), uploaded

    def _uploads(self, destination: str) -> dict[str, str]:
        """{key: link} of pictures already uploaded, so a retry doesn't upload them twice."""
        try:
            lines = (self.ctx.state_dir / "uploads.jsonl").read_text().splitlines()
        except FileNotFoundError:
            return {}
        records = [json.loads(line) for line in lines if line.strip()]
        return {r["key"]: r["url"] for r in records if r["destination"] == destination}

    def _log(self, record: dict[str, Any], name: str = "published.jsonl") -> None:
        """Append to a log in the state folder: what went out, where, and when."""
        self.ctx.state_dir.mkdir(parents=True, exist_ok=True)
        record = {"at": self.ctx.now().isoformat(), **record}
        with (self.ctx.state_dir / name).open("a") as fh:
            fh.write(json.dumps(record) + "\n")
