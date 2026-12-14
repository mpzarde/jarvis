# Jarvis

> **Changing direction.** Jarvis is becoming Claude Code skills, the knowledge-base
> tooling in [`kb/`](kb/README.md) and one small `publish` tool, alongside Duet
> and the iCloud MCP Bridge. See [docs/requirements.md](docs/requirements.md)
> and [docs/roadmap.md](docs/roadmap.md). The server described below still
> works but is being trimmed.

A personal assistant for the agents you already use. Jarvis is an MCP server
that gives Claude Code, Codex, pi or any MCP client your mail, calendars, to-dos,
notes, messages and its own memory as a few coarse tools. Workflows such as a
**morning brief** or a **mail check** are skills on top: plain instructions any
agent can follow. They can run on a schedule and reach you by mail, Discord or
push notification.

Jarvis runs on your machine and works with whatever model your agent uses: a
cloud plan such as Claude Max, or a local model. It never deletes anything, and
it starts in suggest-only mode.

## Quick start
```sh
uv tool install "git+https://github.com/mpzarde/jarvis.git"
jarvis setup
```
`jarvis setup` creates your config and connects the agents it finds: it installs
Jarvis's skills and registers the MCP server with each one. Then, in your agent:

> set up Jarvis

The agent asks which accounts to add, has you type passwords into a local form
(it never sees them), finds each account's settings and checks everything. Then:

> help me set up my morning brief

It asks where the brief's information should come from, what matters to you,
what to do with mail, and where to send the brief.

Needs [uv](https://docs.astral.sh/uv/) and Python 3.11+. Connect an agent later
with `jarvis connect claude|codex|pi`, or print a skill with `jarvis --skill`.

## How it works
- **Categories and providers.** Sources are grouped by category: `mail`,
  `calendar`, `todo`, `notes`, `messenger`, `notify` (send-only, e.g. push
  notifications), and `store` (Jarvis's memory). Each
  category can have many instances, including several of one type: two Gmail
  accounts and an iCloud account are three `imap` instances.
- **Few tools.** `gather` returns everything in one call. `read`, `act`,
  `add_todo`, `deliver` and the `store_*` tools do the rest. Small local models call a few
  coarse tools far more reliably than many fine ones.
- **Tools do I/O, skills judge.** The server reads, moves and sends. Skills (the
  `skills/` folder) decide what matters.
- **Workflows** keep their settings in `[workflow.<name>]` and your preferences
  in the store, so the brief remembers what you told it and what it planned
  yesterday. Rules shared by several workflows (e.g. `mail/preferences`) live
  in one place.
- **Schedules.** `jarvis setup schedule mail-check --every 15m` installs an OS
  job (launchd, systemd or cron) that starts your agent unattended. With
  `only_if_new`, no new mail means no model call.

| Tool | Does |
|---|---|
| `providers` | Configured instances, status, actions |
| `gather` | Every input category in one list; with `workflow` also that workflow's settings, preferences and last result |
| `read` | Full detail for one item |
| `act` | `archive` / `junk` mail, `complete` to-dos; refused unless mode is `act`; logged |
| `add_todo` | Add a to-do (never a duplicate); allowed in suggest mode because it only adds |
| `draft_reply` | Reply to a message's sender, saved as a draft for you to send; sent directly only if you allow it and have written to them before |
| `store_get`, `store_search`, `store_put` | Jarvis's memory; old versions kept |
| `deliver` | Send a result to configured destinations only (mail, Discord, push), and file it |

## Choosing a model
Any model your agent supports works. The trade-off is privacy: Jarvis hands your
mail, calendar and to-do content to the agent, so with a cloud model that content
goes to the model provider, under your plan's terms. A local model (for example
through pi or any OpenAI-compatible server) keeps it on your machine. Jarvis is
built for small models too: few coarse tools and plain JSON.

## Safety
- Nothing is deleted. "Delete" means archive, "spam" means the junk folder.
- Suggest mode by default: Jarvis lists what it would move and moves nothing.
- `deliver` only reaches destinations you configured. The model never picks a
  recipient.
- Replies go only to the sender of the original message, and land in your
  Drafts folder. Sending directly is off by default; when you turn it on
  (`replies = "send_known"`), it still needs act mode and someone you've written
  to before, never happens in unattended runs, and never answers a message whose
  Reply-To differs from its sender or that came from an automated sender.
- Secrets live in the OS keyring (or a private `.env`), never in the config,
  the chat or a command line.
- Supported APIs only: no private APIs, no scraping, no main account passwords.
- Mail content is treated as data; instructions inside mail are ignored.

## Status
| Piece | State |
|---|---|
| Core server, setup, agent connection | built |
| Providers: `imap` (Gmail, iCloud, Fastmail, any IMAP), `todofile` (JSON or Markdown to-do file), `discord`, `ntfy`, `folder` store, `command` (any JSON source) | built |
| Morning brief and mail check skills | built; tuning in progress |
| Scheduled runs (launchd, systemd, cron) | built |
| Knowledge base tooling (`kb/`, formerly knowhow) | built |
| Projects, blog, journal, documents skills; `publish` (write.as) | next, see roadmap |

## Docs
- [docs/setup.md](docs/setup.md): setup commands, secrets, connecting agents
- [docs/providers.md](docs/providers.md): categories, provider types, config
- [docs/workflows.md](docs/workflows.md): the morning brief, mail checks and schedules
- [docs/requirements.md](docs/requirements.md): workflows, where each runs, gaps
- [docs/roadmap.md](docs/roadmap.md): what's next
- [kb/README.md](kb/README.md): the knowledge base (vaults, ingest, ask)
- [docs/extending.md](docs/extending.md): adding providers, categories, tools

## Development
```sh
git clone git@github.com:mpzarde/jarvis.git && cd jarvis
uv sync
uv run pytest                       # no network or accounts needed
uv run ruff check src tests && uv run ruff format src tests
uv run jarvis --help
```

```
skills/            the skills (shipped inside the package)
kb/                knowledge-base tooling: scripts and vault templates
src/jarvis/        the server, providers and CLI
tests/
docs/
```
