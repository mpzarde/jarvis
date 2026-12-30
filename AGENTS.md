# Jarvis

The user's personal system: Claude Code skills, the knowledge-base tooling
(`kb/`) and a small local MCP server with one tool, `publish`, shipped together
as a Claude Code plugin. Duet (with Gmail and the iCloud MCP Bridge as
connectors) reminds, briefs and tidies mail; Claude Code at a desktop does the
real work with Jarvis's skills. The plan and its reasons are in
`docs/requirements.md`; the order of work is `docs/roadmap.md`; who does what
is `docs/workflows.md`.

The older server (mail, calendars, to-dos, store, delivery, scheduled runs)
was retired in 0.2 and lives only in git history. Don't bring it back.

## Principles
- **Tools do the reading and writing, skills do the judging.** I/O lives in the
  server; rules and judgment live in `skills/<name>/SKILL.md`. Safety rules
  (no deletes or edits of posts, named destinations only) are enforced by the
  server, not left to the prompt.
- **Claude first, pi too.** Built for Claude Code, Duet and the Claude apps;
  pi (with a local model) is also supported, through `jarvis connect pi`.
  Skills stay plain instructions with only `name` and `description`
  frontmatter, so any agent can follow them.
- **A local server, started by each agent.** `jarvis serve` runs over stdio,
  started by the agent that uses it (`jarvis connect` registers it). No
  background service, no open port, nothing reachable from outside the Mac.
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
- `.claude-plugin/`: the plugin (`plugin.json`: skills and the server) and a
  marketplace listing this repo. Check with `claude plugin validate .`.
- `src/jarvis/`: the server (`core.py` holds logic and safety rules, `images.py`
  cleans pictures for upload; `server.py` and `cli.py` stay thin), `providers/` (`writeas.py`), setup (`setup.py`,
  `contract.py`, `configfile.py`, `secret_entry.py`) and agent connection
  (`agents.py`: `jarvis connect claude|claude-desktop|pi`).
- `skills/<name>/SKILL.md`: the skills (the plugin's), also shipped in the
  package as `jarvis/_skills`. `.agents/skills` and `.claude/skills` link here.
  Skills that touch the vaults find them through the "Knowledge base" section
  of `~/.claude/CLAUDE.md`.
- `kb/`: the knowledge-base tooling (formerly the knowhow repo): `bin/`
  scripts, `templates/` for the router and vaults (including the vault's
  Obsidian `templates/`), `README.md`, `design.md`. Vault content never lives
  in this repo.
- `docs/`: design notes and guides. `docs/extending.md` explains how to add a
  provider type, category or tool.
- User config: `~/.config/jarvis/config.toml`, written by `jarvis setup`.
  `src/jarvis/config.example.toml` is a reference.

## Working on the code
- Before a change is done: `uv run pytest && uv run ruff check src tests`,
  and `claude plugin validate .` when skills or `.claude-plugin/` change.
  For `kb/` script changes, `bash -n` them and run `setup-kb.sh` with `HOME`
  and `KB_ROOT` pointed at a temporary folder (it writes `~/.claude/CLAUDE.md`).
- Tests never need network, real accounts or the real keyring.
- Keep parsing in pure functions so it can be tested without a service.
- A new provider type declares its setup contract (fields, presets, discover)
  and gets a row in `docs/providers.md`.
- Keep `docs/` and the skills in step with the code.
- Machine-specific notes (local model endpoint, hosts) go in `AGENTS.local.md`,
  which is gitignored.
