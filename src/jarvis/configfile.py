"""Edit the config file in place: comments and order are kept, and every write
leaves a timestamped backup next to it (nothing is destroyed)."""

from __future__ import annotations

import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import tomlkit
from tomlkit.items import Table

from .categories import CATEGORIES, RETIRED_CATEGORIES
from .config import ConfigError, parse

BACKUPS = ".backups"


class ConfigFile:
    def __init__(self, path: Path):
        self.path = path.expanduser()
        self.doc = (
            tomlkit.parse(self.path.read_text()) if self.path.exists() else tomlkit.document()
        )

    # ----- providers -------------------------------------------------------

    @staticmethod
    def split(instance: str, retired: bool = False) -> tuple[str, str]:
        """<category>.<name>. With `retired`, also the older server's sections, to remove them."""
        category, sep, name = instance.partition(".")
        allowed = (
            (*CATEGORIES, *RETIRED_CATEGORIES, "deliver", "workflow") if retired else CATEGORIES
        )
        if not sep or not name or category not in allowed:
            raise ValueError(
                f"instance must be <category>.<name>, e.g. publish.blog (categories: {', '.join(CATEGORIES)})"
            )
        if not name.replace("-", "").replace("_", "").isalnum():
            raise ValueError(f"name {name!r}: use letters, digits, '-' and '_'")
        return category, name

    def provider(self, instance: str) -> Table | None:
        category, name = self.split(instance)
        section = self.doc.get(category)
        return section.get(name) if section is not None else None

    def add_provider(self, instance: str, ptype: str, options: dict[str, Any]) -> None:
        category, name = self.split(instance)
        if self.provider(instance) is not None:
            raise ValueError(f"{instance} already exists; use 'jarvis setup set' to change it")
        if category not in self.doc:
            section = tomlkit.table(is_super_table=True)
            self.doc.add(category, section)
        table = tomlkit.table()
        table.add("type", ptype)
        for key, value in options.items():
            table.add(key, _item(value))
        self.doc[category].add(name, table)

    def set_options(self, instance: str, options: dict[str, Any]) -> None:
        table = self._require(instance)
        for key, value in options.items():
            if key == "type":
                raise ValueError("the type of an instance can't change; add a new instance instead")
            if value is None:
                table.pop(key, None)
            else:
                table[key] = _item(value)

    def remove_provider(self, instance: str) -> None:
        category, name = self.split(instance, retired=True)
        section = self.doc.get(category)
        if section is None or name not in section:
            raise ValueError(f"no instance {instance} in {self.path}")
        del self.doc[category][name]
        if not self.doc[category]:
            del self.doc[category]

    def _require(self, instance: str) -> Table:
        table = self.provider(instance)
        if table is None:
            raise ValueError(f"no instance {instance} in {self.path}")
        return table

    # ----- settings -----------------------------------------------------------

    def set_setting(self, key: str, value: Any) -> None:
        self.doc[key] = value

    def set_table(self, name: str, values: dict[str, Any]) -> None:
        """Set keys in a settings table such as [kb]; None removes a key."""
        if name not in self.doc:
            self.doc.add(name, tomlkit.table())
        table = self.doc[name]
        for key, value in values.items():
            if value is None:
                table.pop(key, None)
            else:
                table[key] = _item(value)
        if not table:
            del self.doc[name]

    def remove_setting(self, key: str) -> None:
        if key not in self.doc or isinstance(self.doc[key], Table):
            raise ValueError(f"no setting {key} in {self.path}")
        del self.doc[key]

    # ----- writing ----------------------------------------------------------

    def text(self) -> str:
        return tomlkit.dumps(self.doc)

    def save(self) -> Path | None:
        """Validate, back up the old file, write atomically. Returns the backup path."""
        text = self.text()
        parse(tomlkit.parse(text).unwrap(), self.path)  # raises ConfigError if invalid
        self.path.parent.mkdir(parents=True, exist_ok=True)
        backup = None
        if self.path.exists():
            backups = self.path.parent / BACKUPS
            backups.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
            backup = backups / f"{self.path.name}.{stamp}"
            shutil.copy2(self.path, backup)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".config-")
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)
        return backup


def _item(value: Any) -> Any:
    if isinstance(value, dict):
        table = tomlkit.inline_table()
        table.update(value)
        return table
    return value


__all__ = ["ConfigFile", "ConfigError"]
