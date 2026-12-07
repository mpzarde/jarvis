"""Provider types, by name.

Built-in types live in jarvis.providers and register themselves with
`@provider_type`. Types from other packages register through the
"jarvis.providers" entry-point group, so they can be installed without touching
this repo.
"""

from __future__ import annotations

import importlib
from importlib.metadata import entry_points

from .categories import CATEGORIES, REQUIRED_BASES, Provider

_TYPES: dict[str, type[Provider]] = {}
_loaded = False

BUILTIN_MODULES = (
    "jarvis.providers.imap",
    "jarvis.providers.folder",
    "jarvis.providers.command",
    "jarvis.providers.todofile",
    "jarvis.providers.ntfy",
    "jarvis.providers.discord",
)


def provider_type(name: str, categories: set[str] | frozenset[str]):
    """Class decorator: register a provider type serving the given categories."""

    def decorate(cls: type[Provider]) -> type[Provider]:
        for category in categories:
            if category not in CATEGORIES:
                raise TypeError(f"provider type {name!r}: unknown category {category!r}")
            missing = [b.__name__ for b in REQUIRED_BASES[category] if not issubclass(cls, b)]
            if missing:
                raise TypeError(
                    f"provider type {name!r} serves {category!r} but does not implement "
                    + ", ".join(missing)
                )
        cls.type_name = name
        cls.categories = frozenset(categories)
        _TYPES[name] = cls
        return cls

    return decorate


def _load() -> None:
    global _loaded
    if _loaded:
        return
    for module in BUILTIN_MODULES:
        importlib.import_module(module)
    for ep in entry_points(group="jarvis.providers"):
        cls = ep.load()  # the class is decorated with @provider_type on import
        if getattr(cls, "type_name", "") not in _TYPES:
            raise TypeError(f"entry point {ep.name!r} did not register a provider type")
    _loaded = True  # only after everything loaded, so a failure is raised again, not hidden


def get(name: str) -> type[Provider]:
    _load()
    try:
        return _TYPES[name]
    except KeyError:
        known = ", ".join(sorted(_TYPES))
        raise KeyError(f"unknown provider type {name!r} (known: {known})") from None


def all_types() -> dict[str, type[Provider]]:
    _load()
    return dict(_TYPES)
