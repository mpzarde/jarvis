"""`command` provider: any program that prints items as JSON.

The escape hatch for new sources (handoff, knowhow, Todoist, ...): no Jarvis
code needed. Options:

    command = ["handoff", "list", "--open", "--json"]   # required; no shell
    read_command = ["handoff", "show", "{id}"]          # optional
    timeout = 30                                        # seconds
    meta = { delegable = true }                         # merged into every item

`command` must print a JSON list of items (or {"items": [...]}); see
docs/providers.md for the item shape. The window is passed in the environment as
JARVIS_SINCE and JARVIS_UNTIL (ISO). `read_command` prints a JSON object, or
plain text that is returned as {"text": ...}.
"""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timedelta
from typing import Any

from ..categories import INPUT_CATEGORIES, ProviderError, Source
from ..contract import Field
from ..items import Item
from ..registry import provider_type


@provider_type("command", categories=set(INPUT_CATEGORIES))
class CommandSource(Source):
    """Any program that prints items as JSON (handoff, knowhow, scripts)."""

    fields = (
        Field(
            "command",
            "Program and arguments that print a JSON list of items (no shell)",
            kind="list",
            required=True,
            example=["handoff", "list", "--open", "--json"],
        ),
        Field("read_command", "Optional; prints one item's detail. {id} is replaced", kind="list"),
        Field("timeout", "Seconds before the command is stopped", kind="int", default=30),
        Field("meta", "Merged into every item's meta", kind="map", example={"delegable": True}),
    )

    def _argv(self, key: str) -> list[str]:
        argv = self.require(key)
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
            raise ProviderError(f"{self.name}: '{key}' must be a list of strings (no shell)")
        return argv

    def _run(self, argv: list[str], env: dict[str, str] | None = None) -> str:
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=float(self.option("timeout", 30)),
                env={**os.environ, **(env or {})},
                check=False,
            )
        except FileNotFoundError:
            raise ProviderError(f"{self.name}: command not found: {argv[0]}") from None
        except subprocess.TimeoutExpired:
            raise ProviderError(f"{self.name}: command timed out") from None
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout).strip()[-500:]
            raise ProviderError(f"{self.name}: exit {proc.returncode}: {tail}")
        return proc.stdout

    def check(self) -> str:
        self._argv("command")
        return "ok"

    def list(self, since: datetime, until: datetime) -> list[Item]:
        out = self._run(
            self._argv("command"),
            {"JARVIS_SINCE": since.isoformat(), "JARVIS_UNTIL": until.isoformat()},
        )
        try:
            data = json.loads(out)
        except json.JSONDecodeError as exc:
            raise ProviderError(f"{self.name}: output is not JSON ({exc})") from None
        if isinstance(data, dict):
            data = data.get("items", [])
        if not isinstance(data, list):
            raise ProviderError(f"{self.name}: expected a JSON list of items")
        extra_meta = dict(self.option("meta") or {})
        items = []
        for raw in data:
            try:
                item = Item.from_dict(raw, category=self.category, provider=self.name)
            except ValueError as exc:
                raise ProviderError(f"{self.name}: {exc}") from None
            item.meta = {**extra_meta, **item.meta}
            items.append(item)
        return items

    def read(self, item_id: str) -> dict[str, Any]:
        if self.option("read_command"):
            argv = [a.replace("{id}", item_id) for a in self._argv("read_command")]
            out = self._run(argv)
            try:
                data = json.loads(out)
            except json.JSONDecodeError:
                return {"text": out}
            return data if isinstance(data, dict) else {"data": data}
        now = self.ctx.now()
        year = timedelta(days=366)
        for item in self.list(now - year, now + year):
            if item.id == item_id:
                return item.to_dict()
        raise ProviderError(f"{self.name}: no item {item_id!r}")
