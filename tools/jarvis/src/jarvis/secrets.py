"""Secret references. Config files hold references, never values.

keychain:<service>/<name>   OS keyring (macOS Keychain, Linux Secret Service)
env:<NAME>                  environment variable (e.g. from ~/.config/jarvis/.env)
"""

from __future__ import annotations

import os

# Option names that must hold a reference, wherever they appear in the config.
SECRET_KEYS = frozenset({"password", "token", "api_key", "client_secret", "secret"})


class SecretError(Exception):
    pass


def is_ref(value: object) -> bool:
    return isinstance(value, str) and value.startswith(("keychain:", "env:"))


def _split_keychain(ref: str) -> tuple[str, str]:
    path = ref.removeprefix("keychain:")
    service, sep, name = path.partition("/")
    if not sep or not service or not name:
        raise SecretError(f"bad keychain reference {ref!r}: use keychain:<service>/<name>")
    return service, name


def resolve(ref: str) -> str:
    if ref.startswith("env:"):
        name = ref.removeprefix("env:")
        value = os.environ.get(name)
        if not value:
            raise SecretError(f"environment variable {name} is not set")
        return value
    if ref.startswith("keychain:"):
        service, name = _split_keychain(ref)
        import keyring  # imported lazily: tests and env-only setups don't need a backend

        value = keyring.get_password(service, name)
        if value is None:
            raise SecretError(
                f"no keyring entry {service}/{name}; set it with: jarvis secret set {ref}"
            )
        return value
    raise SecretError("secrets must be references (keychain:... or env:...), not values")


def store(ref: str, value: str) -> None:
    if not ref.startswith("keychain:"):
        raise SecretError("only keychain: references can be stored")
    service, name = _split_keychain(ref)
    import keyring

    keyring.set_password(service, name, value)


def load_dotenv(path) -> None:
    """Minimal .env loader: KEY=value lines; existing environment wins."""
    try:
        text = path.read_text()
    except FileNotFoundError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))
