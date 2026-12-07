# Jarvis

A personal assistant MCP server plus workflow skills. The server gives agents the
user's mail, calendars, to-dos, notes, messages and memory as a few coarse tools;
skills such as `morning` decide what to do with them. See `README.md`.

## Principles
- **Tools do the reading and writing, skills do the judging.** I/O lives in the
  server; rules and judgment live in `skills/<name>/SKILL.md`. Safety rules
  (suggest mode, no deletes, named destinations) are enforced by the server, not
  left to the prompt.
- **Cross-agent.** Skills are plain instructions with only `name` and
  `description` frontmatter. They work in Claude Code, Codex, pi and other
  agents. The server also offers each skill as an MCP prompt.
- **Any model, local-friendly.** Jarvis runs on the user's machine and works with
  any agent and model, cloud (e.g. a Claude Max plan) or local. A local model is
  recommended, not required, for keeping mail and calendar content on the
  machine. Design for small local models so both work.
- **Nothing is destroyed.** Archive instead of delete, junk folder instead of
  spam reports. Overwrites keep the old version. New actions start gated by
  suggest mode.
- **Few, coarse tools.** Small local models call few, whole-job tools more
  reliably. Prefer a new category or field over a new tool.
- **Platform-independent.** Sources are reached over web protocols (IMAP,
  CalDAV, HTTPS + OAuth). Platform-only sources (Apple Reminders) are optional.
- **Supported APIs only.** No private or reverse-engineered APIs, no scraping, no
  stored main account passwords.
- **No manual setup.** Users install Jarvis, run `jarvis setup`, and an agent does
  the rest through `jarvis setup` commands driven by provider setup contracts.
  Secrets are typed by the user into a prompt or local form, never into a chat
  or onto a command line.
- **Secrets** live in the OS keyring or a private `.env`, never in the repo or
  the config.

## Layout
- `src/jarvis/`: the server (`core.py` holds logic and safety rules; `server.py`
  and `cli.py` stay thin), `providers/`, setup (`setup.py`, `contract.py`,
  `configfile.py`, `secret_entry.py`), agent connection (`agents.py`) and
  scheduled runs (`schedule.py` parses schedules and writes job files, `jobs.py`
  installs them, `runs.py` is `jarvis run`).
- `skills/<name>/SKILL.md`: the skills, shipped in the package as
  `jarvis/_skills`. `.agents/skills` and `.claude/skills` link here.
- `docs/`: design notes and guides. `docs/extending.md` explains how to add a
  provider, category or tool.
- User config: `~/.config/jarvis/config.toml`, written by `jarvis setup`.
  `src/jarvis/config.example.toml` is a reference.

## Working on the code
- Before a change is done: `uv run pytest && uv run ruff check src tests`.
- Tests never need network, real accounts or the real keyring.
- Keep parsing in pure functions so it can be tested without a service.
- A new provider type declares its setup contract (fields, presets, discover)
  and gets a row in `docs/providers.md`.
- Keep `docs/` and the skills in step with the code.
- Machine-specific notes (local model endpoint, hosts) go in `AGENTS.local.md`,
  which is gitignored.
