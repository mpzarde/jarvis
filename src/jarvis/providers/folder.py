"""`folder` store: Markdown files in a folder.

Keys map to paths: "morning/latest" -> <path>/morning/latest.md. Overwriting
keeps the previous version under <path>/.history/, so nothing is destroyed.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any

from ..categories import ProviderError, Store
from ..contract import Field, Preset
from ..registry import provider_type

KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*$")
HISTORY = ".history"


@provider_type("folder", categories={"store"})
class FolderStore(Store):
    """Markdown files in a folder; overwritten entries are kept under .history/."""

    fields = (
        Field(
            "path",
            "Folder for entries",
            kind="path",
            required=True,
            default="~/.local/share/jarvis/store",
        ),
    )
    presets = (
        Preset("local", "A folder on this machine", {"path": "~/.local/share/jarvis/store"}),
    )

    @property
    def root(self) -> Path:
        return Path(self.require("path")).expanduser()

    def _path(self, key: str) -> Path:
        if not KEY.match(key) or ".." in key:
            raise ProviderError(
                f"bad key {key!r}: use letters, digits, '.', '_', '-' and '/' (e.g. morning/latest)"
            )
        return self.root / f"{key}.md"

    def check(self) -> str:
        self.root.mkdir(parents=True, exist_ok=True)
        if not os.access(self.root, os.W_OK):
            raise ProviderError(f"{self.root} is not writable")
        return "ok"

    def get(self, key: str) -> str | None:
        path = self._path(key)
        return path.read_text() if path.exists() else None

    def put(self, key: str, text: str) -> dict[str, Any]:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        kept = None
        if path.exists():
            old = path.read_text()
            if old == text:
                return {"key": key, "changed": False}
            stamp = self.ctx.now().strftime("%Y%m%dT%H%M%S%f")
            backup = self.root / HISTORY / key / f"{stamp}.md"
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_text(old)
            kept = str(backup.relative_to(self.root))
        # Write atomically so a crash never leaves a half-written entry.
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
        os.replace(tmp, path)
        result: dict[str, Any] = {"key": key, "changed": True}
        if kept:
            result["previous_version"] = kept
        return result

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        if not query.strip():
            raise ProviderError("empty query")
        needle = query.lower()
        if not self.root.exists():
            return []
        files = [
            p for p in self.root.rglob("*.md") if HISTORY not in p.relative_to(self.root).parts
        ]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        matches: list[dict[str, Any]] = []
        for path in files:
            key = str(path.relative_to(self.root).with_suffix(""))
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if needle in line.lower():
                    matches.append({"key": key, "line": number, "text": line.strip()[:300]})
                    if len(matches) >= limit:
                        return matches
        return matches
