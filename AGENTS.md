# Jarvis

The user's personal system: Claude Code skills, the knowledge-base tooling
(`kb/`) and a small local MCP server. Duet (with Gmail and the iCloud MCP
Bridge as connectors) reminds, briefs and tidies mail; Claude Code at a desktop
does the real work with Jarvis's skills. The plan and its reasons are in
`docs/requirements.md`; the order of work is `docs/roadmap.md`.

The server still has its older mail, scheduling and delivery features; they
are being retired (roadmap, "Trim the server"). Don't extend them.

## Principles
- **Tools do the reading and writing, skills do the judging.** I/O lives in the
  server; rules and judgment live in `skills/<name>/SKILL.md`. Safety rules
  (suggest mode, no deletes, named destinations) are enforced by the server, not
  left to the prompt.
- **Claude ecosystem.** Built for Claude Code, Duet and the Claude apps. Other
  agents and local models are no longer a goal. Skills stay plain instructions
  with only `name` and `description` frontmatter.
- **Don't duplicate connectors.** Calendars, Reminders, iCloud Drive and iCloud
  Mail come from the iCloud MCP Bridge (a separate repo); Gmail and Google
  Calendar from Claude's connectors. Jarvis adds only what they don't cover.
- **Other repos own their particular jobs** (e.g. posting to zardecki.dev):
  Jarvis hands off to them instead of building them in.
- **Nothing is destroyed.** Archive instead of delete, junk folder instead of
  spam reports. Overwrites keep the old version. In vaults, the user's own
  notes (`journal/`, `projects/`) are written only when asked.
- **Few, coarse tools.** Models call few, whole-job tools more
  reliably. Prefer a new category or field over a new tool.
- **Platform-independent.** Mac, Windows and Linux desktops; vaults move by
  Obsidian Sync (never git).
- **Supported APIs only.** No private or reverse-engineered APIs, no scraping, no
  stored main account passwords.
- **Changed by talking, not by hand.** Settings, rules and preferences change
  when the user asks. Secrets are typed by the user into a prompt or local
  form, never into a chat or onto a command line.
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
- `kb/`: the knowledge-base tooling (formerly the knowhow repo): `bin/`
  scripts, `templates/` for the router and vaults, `README.md`, `design.md`.
  Vault content never lives in this repo.
- `docs/`: design notes and guides. `docs/extending.md` explains how to add a
  provider, category or tool.
- User config: `~/.config/jarvis/config.toml`, written by `jarvis setup`.
  `src/jarvis/config.example.toml` is a reference.

## Working on the code
- Before a change is done: `uv run pytest && uv run ruff check src tests`.
  For `kb/` script changes, `bash -n` them and run `setup-kb.sh` with `HOME`
  and `KB_ROOT` pointed at a temporary folder (it writes `~/.claude/CLAUDE.md`).
- Tests never need network, real accounts or the real keyring.
- Keep parsing in pure functions so it can be tested without a service.
- A new provider type declares its setup contract (fields, presets, discover)
  and gets a row in `docs/providers.md`.
- Keep `docs/` and the skills in step with the code.
- Machine-specific notes (local model endpoint, hosts) go in `AGENTS.local.md`,
  which is gitignored.
