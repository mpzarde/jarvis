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

Bundled skills are also offered as MCP prompts (e.g. `morning`).

## Set up: give your agent the skill
Setup is done by an agent. The only manual step is giving the agent the `jarvis`
skill, the same way herdr does it (`herdr --skill`):

```sh
# Without installing anything (needs uv and access to the repo):
mkdir -p ~/.claude/skills/jarvis              # or ~/.agents/skills/jarvis for pi/Codex
uvx --from "git+ssh://git@github.com/mpzarde/jarvis.git#subdirectory=tools/jarvis" jarvis --skill \
  > ~/.claude/skills/jarvis/SKILL.md

# Or, once installed:
jarvis --skill > <agent skills dir>/jarvis/SKILL.md
```

Then ask the agent to "set up Jarvis". The skill tells it to install Jarvis
(`uv tool install ...`), add your accounts with `jarvis setup`, have you enter
secrets, discover settings, check everything, and connect itself to the server.

How setup works:
- **Contracts.** Every provider type declares its fields, presets (Gmail, iCloud,
  Fastmail, ...) and, where it can, a `discover` step (IMAP finds its archive and
  junk folders). `jarvis setup types` prints them, so the agent can configure any
  type, including ones added later.
- **Many instances.** `mail.gmail`, `mail.work`, `mail.icloud` can all be `imap`.
- **Jarvis writes the config,** not the agent: comments are kept, every change
  is validated, and the old file is kept in `~/.config/jarvis/.backups/`.
- **Secrets never pass through the agent.** `jarvis setup secret <instance>`
  prompts in a terminal, or opens a one-time form on 127.0.0.1 that the agent
  links to. Values go to the OS keyring, or to `~/.config/jarvis/.env` (mode 600)
  on machines without one.
- **JSON with `next` steps** from every `jarvis setup` command, so even a small
  local model can follow the loop.

| Command | Does |
|---|---|
| `jarvis setup status [--check]` | What is configured, what's missing, what to do next |
| `jarvis setup types [category]` | Provider types and their contracts |
| `jarvis setup init` | Create a config (suggest mode, local store, detected timezone) |
| `jarvis setup add <cat>.<name> --type T [--preset P] [--set k=v ...]` | Add an instance |
| `jarvis setup set <instance> k=v ...` | Change options (`k=` removes one; `destinations.me=x` sets a map key) |
| `jarvis setup enable\|disable\|remove <instance>` | Remove keeps a config backup |
| `jarvis setup secret <instance> [--wait]` | Let Martin enter a secret |
| `jarvis setup discover <instance> [--apply]` | Probe the service, suggest options |
| `jarvis setup check [instance]` | Contact providers |
| `jarvis setup deliver <name> --to <instance>:<dest> --file <store>` | Where results go |
| `jarvis setup mode suggest\|act` | Act moves mail for real |
| `jarvis setup mcp [claude\|codex\|pi\|generic]` | How to connect an agent to the server |

Skills ship inside the package (`src/jarvis/agent_skills/`): `jarvis` (setup and
use) and `morning`. `jarvis --skill <name>` prints one. The server also offers
each as an MCP prompt.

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
  contract.py     setup contracts: Field, Preset, validation
  configfile.py   config editing (tomlkit, backups)
  setup.py        `jarvis setup` logic
  secret_entry.py secret prompt / one-time local form
  cli.py          commands (thin)
  providers/      imap, folder, command
  agent_skills/   bundled skills (jarvis, morning)
```
