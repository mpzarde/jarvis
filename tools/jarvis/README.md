# Jarvis MCP server

The Jarvis program: Martin's mail, calendars, to-dos, notes, messages and memory,
offered to any agent as a few coarse MCP tools. Design: [docs/providers.md](../../docs/providers.md).
Extending: [docs/extending.md](../../docs/extending.md).

## Tools
| Tool | Does |
|---|---|
| `providers` | Configured providers, status, actions |
| `gather` | Every input category in one normalized list; failures go to `errors` |
| `read` | Full detail for one item |
| `act` | `archive` / `junk`; refused unless `mode = "act"`; logged to `actions.jsonl` |
| `store_get`, `store_search`, `store_put` | Jarvis's memory (old versions kept) |
| `deliver` | Send to configured destinations only, and file in the store |

Skills in `.agents/skills/` are also offered as MCP prompts (e.g. `morning`).

## Set up
Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```sh
cd tools/jarvis
uv sync
uv run jarvis init                              # writes ~/.config/jarvis/config.toml
$EDITOR ~/.config/jarvis/config.toml
uv run jarvis secret set keychain:jarvis/gmail  # app password, into the OS keyring
uv run jarvis secret set keychain:jarvis/icloud
uv run jarvis providers                         # checks every provider
uv run jarvis call gather '{"since": "24h"}'    # one tool by hand, no agent needed
```

App passwords: Gmail at myaccount.google.com → Security → App passwords (needs
2-step verification). iCloud at account.apple.com → Sign-In and Security →
App-Specific Passwords.

On Linux the keyring needs a Secret Service (GNOME Keyring or KWallet). Without one,
use `env:NAME` references and put the values in `~/.config/jarvis/.env` (mode 600).

## Connect an agent
The server speaks MCP over stdio. Every client runs the same command:

```sh
uv run --project /path/to/jarvis/tools/jarvis jarvis serve
```

- **Claude Code:** `claude mcp add jarvis -- uv run --project /path/to/jarvis/tools/jarvis jarvis serve`
- **pi:** built-in MCP (0.99+) or `pi install npm:pi-mcp-adapter`. Both read the
  standard `mcpServers` JSON (`.mcp.json` or `~/.config/mcp/mcp.json`):
  ```json
  { "mcpServers": { "jarvis": {
      "command": "uv",
      "args": ["run", "--project", "/path/to/jarvis/tools/jarvis", "jarvis", "serve"] } } }
  ```
- **Codex:** in `~/.codex/config.toml`:
  ```toml
  [mcp_servers.jarvis]
  command = "uv"
  args = ["run", "--project", "/path/to/jarvis/tools/jarvis", "jarvis", "serve"]
  ```

HTTP (for agents on other machines) is not built yet (build step 7).

## Develop
```sh
uv run pytest            # all tests; no network or accounts needed
uv run ruff check src tests && uv run ruff format src tests
```

```
src/jarvis/
  categories.py   category contracts (Source, Sender, Store) - start here
  registry.py     provider types by name; built-ins + "jarvis.providers" entry points
  config.py       config loading and validation
  core.py         gather/read/act/store/deliver and the safety rules
  server.py       MCP tools and prompts (thin)
  cli.py          admin commands (thin)
  providers/      imap, folder, command
```
