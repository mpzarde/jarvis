"""Categories: the contracts every provider implements.

A category fixes what Jarvis can ask of a provider. A provider type (imap, folder,
command, ...) declares which categories it serves and implements the matching
base classes below. To add a category: add a `Category` to CATEGORIES, a base class
if it needs new operations, and a line in docs/providers.md.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from .contract import Field, Preset
from .secrets import resolve

if TYPE_CHECKING:
    from .config import Config, ProviderSpec
    from .items import Item


@dataclass(frozen=True)
class Category:
    name: str
    input: bool  # feeds `gather`
    sends: bool = False  # its providers may implement Sender (deliver targets)
    creates: bool = False  # its providers may implement Creator (add_todo)
    stores: bool = False  # is Jarvis's memory


CATEGORIES: dict[str, Category] = {
    c.name: c
    for c in (
        Category("mail", input=True, sends=True),
        Category("calendar", input=True),
        Category("todo", input=True, creates=True),
        Category("notes", input=True),
        Category("messenger", input=True, sends=True),
        Category("notify", input=False, sends=True),
        Category("store", input=False, stores=True),
    )
}
INPUT_CATEGORIES = tuple(c.name for c in CATEGORIES.values() if c.input)


class ProviderError(Exception):
    """A provider failed in a way worth showing the agent (no secrets in the message)."""


@dataclass
class Context:
    """What a provider may use from the running Jarvis."""

    config: Config
    tz: tzinfo
    state_dir: Path

    def now(self) -> datetime:
        return datetime.now(self.tz)


class Provider(ABC):
    """Base for every provider type. One instance per config entry."""

    type_name: ClassVar[str] = ""
    categories: ClassVar[frozenset[str]] = frozenset()
    # Setup contract (see contract.py): what this type needs, and known services.
    fields: ClassVar[tuple[Field, ...]] = ()
    presets: ClassVar[tuple[Preset, ...]] = ()

    def __init__(self, spec: ProviderSpec, ctx: Context):
        self.spec = spec
        self.ctx = ctx

    @property
    def name(self) -> str:
        return self.spec.full_name

    @property
    def category(self) -> str:
        return self.spec.category

    def option(self, key: str, default: Any = None) -> Any:
        """A provider option, falling back to the linked account."""
        if key in self.spec.options:
            return self.spec.options[key]
        return self.spec.account.get(key, default)

    def require(self, key: str) -> Any:
        value = self.option(key)
        if value in (None, ""):
            raise ProviderError(f"{self.name}: missing option '{key}'")
        return value

    def secret(self, key: str) -> str:
        """Resolve a secret option (a keychain:/env: reference)."""
        return resolve(self.require(key))

    def check(self) -> str:
        """Cheap reachability test for `jarvis providers`. Raise on failure."""
        return "ok"

    def discover(self) -> dict[str, Any]:
        """Probe the service and suggest option values, e.g. IMAP folder names.

        Return {"suggest": {option: value}, "info": {...}}. Types that can't
        discover anything leave this as is.
        """
        raise ProviderError(f"{self.name}: type {self.type_name!r} has nothing to discover")


class Source(Provider):
    """Input categories: mail, calendar, todo, notes, messenger."""

    # Actions this provider supports, e.g. ("archive", "junk"). Gated by mode.
    actions: ClassVar[tuple[str, ...]] = ()

    @abstractmethod
    def list(self, since: datetime, until: datetime) -> list[Item]:
        """Items in the window. Mail: arrived in it. Events: overlap it. Tasks: open, due by `until` or undated."""

    @abstractmethod
    def read(self, item_id: str) -> dict[str, Any]:
        """Full detail for one item."""

    def act(self, action: str, ids: list[str]) -> list[dict[str, Any]]:
        """Run an action on items. Return one result per id: {"id", "ok", "error"?}."""
        raise ProviderError(f"{self.name} has no actions")


class Sender(Provider):
    """Categories that can deliver results (mail, messenger, notify).

    Destinations are names from the provider's `destinations` option. The agent
    never supplies an address.
    """

    def destination(self, name: str) -> str:
        destinations = self.option("destinations") or {}
        if name not in destinations:
            known = ", ".join(sorted(destinations)) or "none configured"
            raise ProviderError(f"{self.name}: unknown destination '{name}' (known: {known})")
        return destinations[name]

    @abstractmethod
    def send(self, destination: str, subject: str, body: str) -> dict[str, Any]:
        """Send to a named destination."""


class Creator(Provider):
    """Categories that can take new items (todo). Optional, like Sender.

    Adding is additive and never destroys anything, so it is not gated by mode.
    Implementations must not create a duplicate: when an open item with the same
    `source` (or, without one, the same title) exists, return it instead.
    """

    @abstractmethod
    def add(
        self, title: str, due: str | None, notes: str | None, source: str | None
    ) -> dict[str, Any]:
        """Add an item. Return {"id", "created": bool, ...}."""


class Replier(Provider):
    """Mail providers that can answer a message (draft_reply). Optional, like Sender.

    The recipient always comes from the original message (Reply-To or From),
    never from the agent. A reply is saved as a draft unless `may_send` is true
    and the provider's own checks pass (e.g. the user has written to that address
    before). Nothing is deleted.
    """

    @abstractmethod
    def reply(self, item_id: str, body: str, may_send: bool, why_not: str) -> dict[str, Any]:
        """Draft (or send) a reply. Return {"action": "drafted"|"sent", "to", "subject", ...}."""


class Store(Provider):
    """Jarvis's memory: Markdown entries addressed by key (e.g. morning/latest)."""

    @abstractmethod
    def get(self, key: str) -> str | None: ...

    @abstractmethod
    def put(self, key: str, text: str) -> dict[str, Any]:
        """Write an entry. Must keep the previous version: nothing is destroyed."""

    @abstractmethod
    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]: ...


# Which base class a provider must implement to serve each category. Sending is
# optional for input categories (a mail or messenger provider may be read-only;
# `deliver` checks for Sender) and required for send-only ones (notify).
REQUIRED_BASES: dict[str, tuple[type, ...]] = {
    name: tuple(
        base
        for base, needed in (
            (Source, cat.input),
            (Store, cat.stores),
            (Sender, cat.sends and not cat.input),
        )
        if needed
    )
    for name, cat in CATEGORIES.items()
}
