"""Categories: the contracts every provider implements.

A category fixes what Jarvis can ask of a provider. A provider type (writeas,
...) declares which categories it serves and implements the matching base class
below. To add a category: add a `Category` to CATEGORIES, a base class with its
operations, and a line in docs/providers.md.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from .contract import Field, Preset
from .images import Picture
from .secrets import resolve

if TYPE_CHECKING:
    from .config import Config, ProviderSpec


@dataclass(frozen=True)
class Category:
    name: str
    summary: str


CATEGORIES: dict[str, Category] = {
    c.name: c
    for c in (Category("publish", "Places a finished piece of writing is posted, e.g. a blog"),)
}

# Categories of the older server, retired in 0.2. A config that still has them
# loads; they are ignored and listed by `jarvis setup status` for removal.
RETIRED_CATEGORIES = ("mail", "calendar", "todo", "notes", "messenger", "notify", "store")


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
        """Cheap reachability test for `jarvis setup check`. Raise on failure."""
        return "ok"

    def discover(self) -> dict[str, Any]:
        """Probe the service and suggest option values.

        Return {"suggest": {option: value}, "info": {...}}. Types that can't
        discover anything leave this as is.
        """
        raise ProviderError(f"{self.name}: type {self.type_name!r} has nothing to discover")

    @classmethod
    def login_field(cls) -> str | None:
        """The secret field `jarvis setup login` fills, or None if the type has no login."""
        return None

    def login(self, user: str, password: str) -> str:
        """Trade a user name and password, typed by the user, for a token. The password
        is used once and never stored."""
        raise ProviderError(f"{self.name}: type {self.type_name!r} has no login")


class Publisher(Provider):
    """The publish category: post a finished piece of writing.

    Posting only adds: a publisher never edits or deletes an existing post. The
    destination is the instance itself (e.g. publish.blog); the agent never
    supplies a URL or an address.
    """

    @abstractmethod
    def publish(self, title: str, body: str, draft: bool) -> dict[str, Any]:
        """Post. Return {"url", "id", "draft": bool, ...}."""

    def check_images(self) -> None:
        """Raise ProviderError if this destination has nowhere to put pictures."""
        raise ProviderError(
            f"{self.name} can't upload pictures; use links to pictures already online"
        )

    def upload_image(self, picture: Picture, alt: str) -> str:
        """Upload a picture for a post and return its public link."""
        raise NotImplementedError


# Which base class a provider must implement to serve each category.
REQUIRED_BASES: dict[str, tuple[type, ...]] = {"publish": (Publisher,)}
