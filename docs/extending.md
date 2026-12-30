# Extending Jarvis

Jarvis adds only what Claude's connectors and the iCloud MCP Bridge don't
cover. Before adding anything here, check that no connector does it and that
another repo doesn't own the job (see AGENTS.md). Most new work is a skill
(`skills/<name>/SKILL.md`, with only `name` and `description` frontmatter).
For code, pick the lightest option that works.

## 1. A built-in provider type
A new place to publish to (e.g. another blog platform).

1. Add `src/jarvis/providers/<type>.py`:
   ```python
   from ..categories import ProviderError, Publisher
   from ..registry import provider_type

   @provider_type("ghost", categories={"publish"})
   class Ghost(Publisher):
       def check(self) -> str: ...                  # cheap reachability test
       def publish(self, title, body, draft) -> dict: ...   # {"id", "url", "draft"}
   ```
   - Implement the category's base class (`Publisher` for publish). Posting
     only adds: never edit or delete an existing post.
   - If the platform hosts pictures, implement `check_images()` and
     `upload_image(picture, alt)` (returns the public link). `core.py` finds,
     cleans and replaces them. Without these, a post with local pictures is refused.
   - A type whose token comes from a login implements `login_field()` and
     `login(user, password)`; `jarvis setup login` then works for it.
   - Web APIs go through `jarvis.http.request`, which tests replace with a fake
     (the `fake_http` fixture; see `tests/test_writeas.py`).
   - Read options with `self.option(...)` / `self.require(...)` (these fall back
     to the linked account) and secrets with `self.secret("password")`.
   - Raise `ProviderError` with a clear message. Never put a secret in it.
   - Declare the **setup contract** so `jarvis setup` (and the agent) can
     configure the type without code changes elsewhere:
     ```python
     fields = (
         Field("site", "Your Ghost site", required=True, example="https://blog.example.com"),
         Field("key", "Admin API key", kind="secret", required=True),
     )
     presets = (Preset("ghost-pro", "A Ghost(Pro) site", {}, "Admin API key: Settings → Integrations ..."),)

     def discover(self) -> dict:   # optional: probe and suggest options
         return {"suggest": {...}, "info": {...}}
     ```
     Field kinds: text, secret, int, bool, list, map, choice, path. Secret fields
     are never set on the command line: setup gives them a keyring reference and
     collects the value from the user. Once a type declares fields, unknown options
     in its config are errors.
2. Add the module to `BUILTIN_MODULES` in `registry.py`.
3. Add tests in `tests/`. Keep parsing in pure functions so it can be tested
   without the service (see `post_url` in `writeas.py`). Tests must not need network
   or accounts.
4. Document the type in [providers.md](providers.md). Its fields and presets
   document themselves through `jarvis setup types`.

## 2. A provider type in another package
A separate Python package can register types without touching this repo:

```toml
# its pyproject.toml
[project.entry-points."jarvis.providers"]
ghost = "jarvis_ghost:Ghost"
```

Install it into the same environment (`uv add` or `uv pip install`) and use
`type = "ghost"` in the config.

## 3. A new category
Rare: only when no category fits and no connector covers it.

1. Add a `Category(...)` to `CATEGORIES` in `categories.py`. If it needs new
   operations, add a base class there too.
2. Add its operation to `core.py` (with its safety rule) and, if no existing
   tool fits, a tool in `server.py`.
3. Add it to the table in [providers.md](providers.md).

## 4. A new tool
Be reluctant: models call few, coarse tools more reliably. Prefer adding a
category or a field to an existing tool. If a new tool is needed, put the logic and
safety checks in `core.py`, a thin wrapper in `server.py`, and tests for both.

## Rules that apply to every change
- Nothing is destroyed: move, label, or write a new version. Never delete.
- Anything outward-facing reaches only destinations named in the config.
- Supported APIs only. No private APIs, no scraping, no main account passwords.
- Platform-independent unless the source only exists on one platform.
- `uv run pytest` and `uv run ruff check` pass before a change is done.
