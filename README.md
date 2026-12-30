# Jarvis

> My personal setup, shared as an example; built for my own workflow.

A personal system for Claude Code. Jarvis is:
- **Skills** for the work done at a desktop: `projects`, `journal`, `blog`,
  `500px`, `documents`, `weekly-review`, and the knowledge-base skills `kb-ingest`,
  `kb-ask`, `kb-lint`, `kb-import`.
- **Knowledge-base tooling** ([`kb/`](kb/README.md)): LLM-maintained Obsidian
  vaults, one per domain, kept in step by Obsidian Sync.
- **A small local MCP server**, for Claude Code, the Claude desktop app and
  pi: `settings` and `configure` keep your folders (knowledge base, vault,
  documents) and blogs in one config every agent shares, and `publish` posts a
  finished piece, with its pictures, to write.as (or text to a WriteFreely blog).

It works alongside:
- **Duet**, which sends the morning brief and reminders and tidies mail.
- **The iCloud MCP Bridge**, which serves calendars, Reminders, iCloud Drive,
  Photos and iCloud Mail.
- **Claude's Gmail and Google Calendar connectors.**

Why it's shaped this way: [docs/requirements.md](docs/requirements.md). What's
next: [docs/roadmap.md](docs/roadmap.md).

## Install
On a Mac or Linux machine where your claude.ai account already has the Jarvis
plugin (uploaded once, see below), there's nothing to install: the plugin's
server installs uv and Jarvis itself the first time an agent starts it. To set
one up from scratch, or to get the `jarvis` command in a terminal:
```sh
brew install uv                       # or see https://docs.astral.sh/uv/
uv tool install "git+ssh://git@github.com/mpzarde/jarvis.git"
jarvis setup                          # creates ~/.config/jarvis/config.toml
```
`jarvis setup` also connects every agent it finds (`jarvis connect <agent>`
for one later). Jarvis is a local MCP server: each agent starts its own copy when it needs it
(no background service, no open port). `connect` registers it and links the
skills: for Claude Code by installing the Jarvis plugin (server and every
skill); for pi through `pi mcp add` and `~/.agents/skills`; for the Claude
desktop app in its config file (its chat gets the tools). Connecting either
Claude agent connects both, and builds a plugin zip you can upload to your
claude.ai account (Customize > Plugins) to get the skills in the desktop app
and Cowork too; `jarvis package` builds it on its own. Run it again after
upgrading Jarvis. Then ask
your agent to "configure Jarvis": the `configure` skill asks where your
knowledge base and documents live and which blog to use, saves the answers,
and fixes everything else (vault, folders, Obsidian settings, links).
`jarvis setup doctor` shows what's set up and what isn't.

## What to say
| Say | Skill |
|---|---|
| "start a new project", "where's Big Red Country at?", "what should I work on?" | `projects` |
| "help me write today's journal", "look back at my week" | `journal` |
| "let's write a post about ...", "publish it" | `blog` |
| "put this photo on 500px" | `500px` |
| "file the documents inbox", "where's my car insurance?" | `documents` |
| "weekly review" | `weekly-review` |
| "set up Jarvis", "file documents somewhere else", "add my blog" | `configure` |
| "ingest the inbox", "what do I know about ...?" | `kb-ingest`, `kb-ask` |

## Principles
- **Tools do the reading and writing, skills do the judging.** Safety rules
  are in the server: `publish` reaches only destinations named in the config,
  never edits or deletes a post, and logs every post.
- **Nothing is destroyed.** The user's own notes (journal, projects) are
  written only when asked, and only appended to.
- **Secrets** live in the OS keyring (or a private `.env`). Passwords are typed
  into a terminal prompt or a local form, never into a chat or a command line.
- **Supported APIs only.**

## Docs
- [docs/setup.md](docs/setup.md): setup commands, secrets, the plugin
- [docs/workflows.md](docs/workflows.md): each workflow, who runs it, where things live
- [docs/providers.md](docs/providers.md): the `publish` category and its provider types
- [docs/extending.md](docs/extending.md): adding a provider type, category or tool
- [kb/README.md](kb/README.md): the knowledge base
- [docs/requirements.md](docs/requirements.md), [docs/roadmap.md](docs/roadmap.md)

## Development
```sh
git clone git@github.com:mpzarde/jarvis.git && cd jarvis
uv sync
uv run pytest                       # no network, accounts or keyring needed
uv run ruff check src tests && uv run ruff format src tests
claude plugin validate .
```

```
.claude-plugin/    plugin and marketplace manifests
skills/            the skills (the plugin's, and shipped inside the package)
kb/                knowledge-base tooling: scripts and vault templates
src/jarvis/        the server, the writeas provider, setup and the CLI
tests/
docs/
```

The older server (mail, calendars, to-dos, a store, scheduled runs, the
morning brief and mail check) was retired in 0.2; it's in the git history.
A config from it still loads: `jarvis setup status` lists the retired
sections, and `jarvis setup remove <name>` removes them.
