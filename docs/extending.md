# Extending Jarvis

Jarvis grows by adding providers (new sources for an existing category) and,
less often, categories. Pick the lightest option that works.

## 1. A new source, no code: a `command` provider
If the source has a CLI, or you can write a short script for it, point a
`command` provider at it:

```toml
[todo.todoist]
type = "command"
command = ["todoist-jarvis"]          # prints a JSON list of items
read_command = ["todoist-jarvis", "show", "{id}"]   # optional
meta = { delegable = false }
```

The script reads the window from `JARVIS_SINCE` / `JARVIS_UNTIL` (ISO) and prints
items in the shape from [providers.md](providers.md): at least `id` and `title`.
Extra fields land in `meta`. Keep these scripts with the tool they wrap, or anywhere on your PATH.

Good for: read-only sources, prototypes, tools you already have.

## 2. A built-in provider type
When a source needs actions (archive, complete, send), real auth, or is used often.

1. Add `src/jarvis/providers/<type>.py`:
   ```python
   from ..categories import ProviderError, Source
   from ..items import Item
   from ..registry import provider_type

   @provider_type("caldav", categories={"calendar"})
   class CalDav(Source):
       def check(self) -> str: ...                  # cheap reachability test
       def list(self, since, until) -> list[Item]: ...
       def read(self, item_id) -> dict: ...
   ```
   - Implement the base classes the category needs (`Source` for input, `Store`
     for store, `Sender` for send-only categories such as `notify`). Add
     `Sender` to an input type for `send` and `Creator` for `add_todo`. Set
     `actions = (...)` and implement `act` for actions.
   - Web APIs go through `jarvis.http.request`, which tests replace with a fake
     (see `tests/test_notify.py`).
   - Read options with `self.option(...)` / `self.require(...)` (these fall back
     to the linked account) and secrets with `self.secret("password")`.
   - Raise `ProviderError` with a clear message. Never put a secret in it.
   - Declare the **setup contract** so `jarvis setup` (and the agent) can
     configure the type without code changes elsewhere:
     ```python
     fields = (
         Field("url", "CalDAV server", required=True, example="https://caldav.icloud.com"),
         Field("user", "Login", required=True),
         Field("password", "App-specific password", kind="secret", required=True),
         Field("calendars", "Calendar names, or * for all", kind="list", default=["*"]),
     )
     presets = (Preset("icloud", "iCloud Calendar", {"url": "https://caldav.icloud.com"},
                       "App-specific password: https://account.apple.com ..."),)

     def discover(self) -> dict:   # optional: probe and suggest options
         return {"suggest": {"calendars": [...]}, "info": {...}}
     ```
     Field kinds: text, secret, int, bool, list, map, choice, path. Secret fields
     are never set on the command line: setup gives them a keyring reference and
     collects the value from the user. Once a type declares fields, unknown options
     in its config are errors.
2. Add the module to `BUILTIN_MODULES` in `registry.py`.
3. Add tests in `tests/`. Keep parsing in pure functions so it can be tested
   without the service (see `test_imap_parse.py`). Tests must not need network
   or accounts.
4. Document the type in [providers.md](providers.md). Its fields and presets
   document themselves through `jarvis setup types`.

## 3. A provider type in another package
A separate Python package can register types without touching this repo:

```toml
# its pyproject.toml
[project.entry-points."jarvis.providers"]
todoist = "jarvis_todoist:TodoistProvider"
```

Install it into the same environment (`uv add` or `uv pip install`) and use
`type = "todoist"` in the config.

## 4. A new category
Rare: only when no existing category fits (e.g. `files`, `finance`).

1. Add a `Category(...)` to `CATEGORIES` in `categories.py`. If it needs new
   operations, add a base class there too.
2. If it is an input category, `gather` picks it up automatically. If it needs a
   new kind of operation, add it to `core.py` (with its safety rule) and a tool
   in `server.py`.
3. Add it to the table in [providers.md](providers.md).

## 5. A new tool
Be reluctant: few, coarse tools keep the 27B model reliable. Prefer adding a
category or a field to an existing tool. If a new tool is needed, put the logic and
safety checks in `core.py`, a thin wrapper in `server.py`, and tests for both.

## Rules that apply to every change
- Nothing is destroyed: move, label, or write a new version. Never delete.
- New actions start gated by `mode`.
- Supported APIs only. No private APIs, no scraping, no main account passwords.
- Platform-independent unless the source only exists on one platform.
- `uv run pytest` and `uv run ruff check` pass before a change is done.
