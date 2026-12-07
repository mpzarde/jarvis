"""The normalized item every input provider returns."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Fields an item may carry, in the order they are emitted.
FIELDS = (
    "category",
    "provider",
    "id",
    "title",
    "from",
    "date",
    "start",
    "end",
    "due",
    "snippet",
    "url",
    "actions",
    "meta",
)


@dataclass
class Item:
    category: str
    provider: str
    id: str
    title: str = ""
    sender: str | None = None  # emitted as "from"
    date: str | None = None  # when a message arrived (ISO)
    start: str | None = None  # events (ISO)
    end: str | None = None
    due: str | None = None  # tasks (ISO date or time)
    snippet: str | None = None
    url: str | None = None
    actions: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def sort_key(self) -> str:
        return self.start or self.due or self.date or ""

    def to_dict(self) -> dict[str, Any]:
        raw = {
            "category": self.category,
            "provider": self.provider,
            "id": self.id,
            "title": self.title,
            "from": self.sender,
            "date": self.date,
            "start": self.start,
            "end": self.end,
            "due": self.due,
            "snippet": self.snippet,
            "url": self.url,
            "actions": self.actions,
            "meta": self.meta,
        }
        return {k: v for k, v in raw.items() if v not in (None, "", [], {})}

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, category: str, provider: str) -> Item:
        """Build an item from JSON written by an external command.

        `category` and `provider` always come from the config, never from the data.
        """
        if not isinstance(data, dict):
            raise ValueError(f"item must be an object, got {type(data).__name__}")
        if not data.get("id"):
            raise ValueError("item is missing 'id'")
        unknown = set(data) - set(FIELDS)
        meta = dict(data.get("meta") or {})
        for key in unknown:  # keep extra fields rather than drop them
            meta[key] = data[key]
        return cls(
            category=category,
            provider=provider,
            id=str(data["id"]),
            title=str(data.get("title") or ""),
            sender=data.get("from"),
            date=data.get("date"),
            start=data.get("start"),
            end=data.get("end"),
            due=data.get("due"),
            snippet=data.get("snippet"),
            url=data.get("url"),
            actions=list(data.get("actions") or []),
            meta=meta,
        )
