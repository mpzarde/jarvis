"""`todofile` to-do provider: a JSON or Markdown file of tasks.

The format follows the file extension.

JSON (.json): a list of objects
    [{"id": "call-bank", "title": "Call the bank", "due": "2026-12-09",
      "done": false, "created": "2026-12-06", "source": "mail:123.45", "notes": "..."}]
    Only "title" is required. Other fields are kept as they are.

Markdown (.md, .txt): one task per line
    - [ ] Call the bank due:2026-12-09 !high
    - [x] Pay hydro
    `due:YYYY-MM-DD`, `📅 YYYY-MM-DD` (Obsidian Tasks) and `!high` are optional.
    Other lines are left alone.

Nothing is deleted: completing a task marks it done, and every write keeps the
previous file as <file>.bak.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..categories import Creator, ProviderError, Source
from ..contract import Field, Preset
from ..items import Item
from ..registry import provider_type

_TASK = re.compile(r"^(?P<indent>\s*)[-*] \[(?P<mark>[ xX])\] (?P<body>.+)$")
_DUE = re.compile(r"(?:due:|📅\s*)(\d{4}-\d{2}-\d{2})")
_PRIORITY = re.compile(r"(?<!\S)!(high|medium|low)\b")


def _slug(text: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "task"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def _md_id(title: str) -> str:
    return hashlib.sha1(title.strip().lower().encode()).hexdigest()[:10]


def _check_due(due: str | None) -> str | None:
    if not due:
        return None
    try:
        (datetime if "T" in due else date).fromisoformat(due)
    except ValueError:
        raise ProviderError(f"due must be an ISO date like 2026-12-09, got {due!r}") from None
    return due


@provider_type("todofile", categories={"todo"})
class TodoFile(Source, Creator):
    """To-dos in a JSON or Markdown file on this machine (format from the extension)."""

    actions = ("complete",)
    fields = (
        Field(
            "path",
            "The to-do file: .json (list of objects) or .md/.txt (checkbox lines)",
            kind="path",
            required=True,
            example="~/todo.md",
        ),
        Field("meta", "Merged into every item's meta", kind="map", example={"delegable": True}),
    )
    presets = (
        Preset("json", "A JSON list of tasks", {"path": "~/jarvis-todos.json"}),
        Preset("markdown", "Markdown checkboxes, easy to edit by hand", {"path": "~/todo.md"}),
    )

    # ----- file handling ----------------------------------------------------------

    @property
    def path(self) -> Path:
        return Path(self.require("path")).expanduser()

    @property
    def is_json(self) -> bool:
        return self.path.suffix.lower() == ".json"

    def _read_json(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text() or "[]")
        except json.JSONDecodeError as exc:
            raise ProviderError(f"{self.path} is not valid JSON: {exc}") from None
        if isinstance(data, dict):
            data = data.get("items", data.get("todos", []))
        if not isinstance(data, list):
            raise ProviderError(f"{self.path} must hold a JSON list of tasks")
        return [t for t in data if isinstance(t, dict)]

    def _lines(self) -> list[str]:
        return self.path.read_text().splitlines() if self.path.exists() else []

    def _write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            shutil.copy2(self.path, self.path.with_name(self.path.name + ".bak"))
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=f".{self.path.name}.")
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
        os.replace(tmp, self.path)

    def _write_json(self, tasks: list[dict[str, Any]]) -> None:
        self._write(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n")

    # ----- normalized tasks -------------------------------------------------------

    def _tasks(self) -> list[dict[str, Any]]:
        """Every task as {id, title, due, done, notes, source, priority, raw}."""
        if self.is_json:
            tasks, taken = [], set()
            for raw in self._read_json():
                tid = str(raw.get("id") or _slug(str(raw.get("title", "")), taken))
                taken.add(tid)
                tasks.append(
                    {
                        "id": tid,
                        "title": str(raw.get("title", "")),
                        "due": raw.get("due"),
                        "done": bool(raw.get("done")),
                        "notes": raw.get("notes") or raw.get("snippet"),
                        "source": raw.get("source"),
                        "priority": raw.get("priority"),
                        "raw": raw,
                    }
                )
            return tasks
        tasks = []
        for number, line in enumerate(self._lines()):
            match = _TASK.match(line)
            if not match:
                continue
            body = match.group("body")
            due = _DUE.search(body)
            priority = _PRIORITY.search(body)
            title = _PRIORITY.sub("", _DUE.sub("", body)).strip()
            tasks.append(
                {
                    "id": _md_id(title),
                    "title": title,
                    "due": due.group(1) if due else None,
                    "done": match.group("mark") != " ",
                    "notes": None,
                    "source": None,
                    "priority": priority.group(1) if priority else None,
                    "line": number,
                }
            )
        return tasks

    def _item(self, task: dict[str, Any]) -> Item:
        meta: dict[str, Any] = dict(self.option("meta") or {})
        for key in ("priority", "source"):
            if task.get(key):
                meta[key] = task[key]
        return Item(
            category=self.category,
            provider=self.name,
            id=task["id"],
            title=task["title"],
            due=task["due"],
            snippet=task.get("notes"),
            actions=list(self.actions),
            meta=meta,
        )

    # ----- Source -----------------------------------------------------------------

    def check(self) -> str:
        if not self.path.exists():
            return f"ok (no file yet; created on first add: {self.path})"
        return f"ok ({sum(not t['done'] for t in self._tasks())} open)"

    def list(self, since: datetime, until: datetime) -> list[Item]:
        cutoff = until.date().isoformat()
        return [
            self._item(t)
            for t in self._tasks()
            if not t["done"] and (not t["due"] or str(t["due"])[:10] <= cutoff)
        ]

    def read(self, item_id: str) -> dict[str, Any]:
        for task in self._tasks():
            if task["id"] == item_id:
                detail = self._item(task).to_dict()
                detail["done"] = task["done"]
                return detail
        raise ProviderError(f"{self.name}: no task {item_id!r}")

    def act(self, action: str, ids: list[str]) -> list[dict[str, Any]]:
        wanted = set(ids)
        found: set[str] = set()
        today = self.ctx.now().date().isoformat()
        if self.is_json:
            raw = self._read_json()
            tasks = self._tasks()
            for task, entry in zip(tasks, raw, strict=True):
                if task["id"] in wanted:
                    entry["id"] = task["id"]
                    entry["done"] = True
                    entry["completed"] = today
                    found.add(task["id"])
            if found:
                self._write_json(raw)
        else:
            lines = self._lines()
            for task in self._tasks():
                if task["id"] in wanted:
                    lines[task["line"]] = lines[task["line"]].replace("[ ]", "[x]", 1)
                    found.add(task["id"])
            if found:
                self._write("\n".join(lines) + "\n")
        return [
            {"id": i, "ok": i in found, **({} if i in found else {"error": "no such task"})}
            for i in ids
        ]

    # ----- Creator ----------------------------------------------------------------

    def add(
        self, title: str, due: str | None, notes: str | None, source: str | None
    ) -> dict[str, Any]:
        title = " ".join(title.split())
        if not title:
            raise ProviderError("title is empty")
        due = _check_due(due)
        for task in self._tasks():
            if task["done"]:
                continue
            same_source = source and task.get("source") == source
            if same_source or task["title"].lower() == title.lower():
                return {"id": task["id"], "created": False, "note": "already on the list"}
        today = self.ctx.now().date().isoformat()
        if self.is_json:
            raw = self._read_json()
            tid = _slug(title, {t["id"] for t in self._tasks()})
            entry: dict[str, Any] = {
                "id": tid,
                "title": title,
                "due": due,
                "done": False,
                "created": today,
            }
            if notes:
                entry["notes"] = notes
            if source:
                entry["source"] = source
            raw.append(entry)
            self._write_json(raw)
            return {"id": tid, "created": True, "file": str(self.path)}
        if "\n" in title:
            raise ProviderError("title must be one line")
        line = f"- [ ] {title}" + (f" due:{due}" if due else "")
        lines = self._lines()
        self._write("\n".join([*lines, line]) + "\n")
        return {"id": _md_id(title), "created": True, "file": str(self.path)}
