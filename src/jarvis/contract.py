"""Setup contracts: how a provider type describes its own configuration.

Every provider type declares `fields` (what it needs), optional `presets` (known
services such as Gmail or iCloud) and, optionally, a `discover` classmethod that
probes the service and suggests values. `jarvis setup` uses the contract to add,
check and fix provider instances, so an agent (or a future TUI) can configure any
type without knowing it in advance.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

KINDS = ("text", "secret", "int", "bool", "list", "map", "choice", "path")


@dataclass(frozen=True)
class Field:
    name: str
    help: str
    kind: str = "text"
    required: bool = False
    default: Any = None
    example: Any = None
    choices: tuple[str, ...] = ()

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"field {self.name!r}: unknown kind {self.kind!r}")


@dataclass(frozen=True)
class Preset:
    """Known values for a service, e.g. Gmail over IMAP."""

    name: str
    help: str
    values: dict[str, Any] = field(default_factory=dict)
    secret_help: str = ""  # how the user gets the secret (e.g. app password URL)


def describe(cls) -> dict[str, Any]:
    """A type's contract as JSON-friendly data."""
    return {
        "type": cls.type_name,
        "categories": sorted(cls.categories),
        "summary": (cls.__doc__ or "").strip().splitlines()[0] if cls.__doc__ else "",
        "fields": [
            {k: v for k, v in asdict(f).items() if v not in (None, (), "")} for f in cls.fields
        ],
        "presets": [asdict(p) for p in cls.presets],
        "actions": list(getattr(cls, "actions", ())),
        "can_send": hasattr(cls, "send"),
        "can_discover": cls.discover is not _base_discover(),
    }


def _base_discover():
    from .categories import Provider

    return Provider.discover


def preset(cls, name: str) -> Preset:
    for p in cls.presets:
        if p.name == name:
            return p
    known = ", ".join(p.name for p in cls.presets) or "none"
    raise ValueError(f"type {cls.type_name!r} has no preset {name!r} (known: {known})")


def secret_fields(cls) -> list[Field]:
    return [f for f in cls.fields if f.kind == "secret"]


def coerce(f: Field, value: Any) -> Any:
    """Turn a command-line string into the field's type. Non-strings pass through."""
    if not isinstance(value, str):
        return value
    if f.kind == "int":
        return int(value)
    if f.kind == "bool":
        if value.lower() in ("true", "yes", "1", "on"):
            return True
        if value.lower() in ("false", "no", "0", "off"):
            return False
        raise ValueError(f"{f.name}: expected true/false, got {value!r}")
    if f.kind in ("list", "map"):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            if f.kind == "list":
                return [v.strip() for v in value.split(",") if v.strip()]
            raise ValueError(f"{f.name}: expected a JSON object, got {value!r}") from None
        expected = list if f.kind == "list" else dict
        if not isinstance(parsed, expected):
            raise ValueError(f"{f.name}: expected a JSON {expected.__name__}")
        return parsed
    if f.kind == "choice" and value not in f.choices:
        raise ValueError(f"{f.name}: must be one of {list(f.choices)}")
    return value


def validate(cls, options: dict[str, Any]) -> list[str]:
    """Problems with a provider's options. Types without declared fields aren't checked."""
    if not cls.fields:
        return []
    known = {f.name for f in cls.fields}
    problems = [
        f"unknown option {key!r} (known: {', '.join(sorted(known))})"
        for key in options
        if key not in known
    ]
    for f in cls.fields:
        value = options.get(f.name)
        if f.required and value in (None, "", [], {}):
            problems.append(f"missing required option {f.name!r}: {f.help}")
        elif value is not None and f.kind == "choice" and value not in f.choices:
            problems.append(f"{f.name} must be one of {list(f.choices)}")
    return problems
