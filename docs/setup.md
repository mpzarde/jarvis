# Setting up Jarvis

The only commands a person runs are `uv tool install` and `jarvis setup`.
Everything else is done by an agent through the `jarvis` skill.

## 1. Install and connect
```sh
uv tool install "git+https://github.com/mpzarde/jarvis.git"
jarvis setup
```
`jarvis setup` (no arguments):
1. creates `~/.config/jarvis/config.toml` in suggest mode, with your timezone and
   a local store (`~/.local/share/jarvis/store`);
2. finds supported agents on your PATH and, for each one you accept,
   **connects** it: links Jarvis's skills into the agent's skills folder and
   registers the MCP server through the agent's own CLI.

| Agent | Skills folder | Registered with |
|---|---|---|
| Claude Code | `~/.claude/skills/` | `claude mcp add --scope user jarvis -- jarvis serve` |
| Codex | `~/.agents/skills/` | `codex mcp add jarvis -- jarvis serve` |
| pi | `~/.agents/skills/` | `pi mcp add jarvis -- jarvis serve` |

Later: `jarvis connect [claude|codex|pi]`. Skills are symlinks into the installed
package, so `uv tool upgrade jarvis` updates them. A different skill with the
same name is never overwritten (`--force` moves it aside). For other MCP
clients, `jarvis setup mcp generic` prints the server definition, and
`jarvis --skill <name>` prints a skill.

## 2. In the agent
- **"set up Jarvis"**: the `jarvis` skill adds your accounts and sources.
- **"help me set up my morning brief"**: the `morning` skill asks where the
  information comes from, what matters, what to do with mail and where the
  brief goes, and saves the answers.

## How the agent configures Jarvis
Every `jarvis setup <action>` prints JSON with a `next` list, so even a small
local model can follow the loop.

| Command | Does |
|---|---|
| `jarvis setup status [--check]` | What is configured, what's missing, what to do next |
| `jarvis setup types [category]` | Provider types and their setup contracts |
| `jarvis setup add <cat>.<name> --type T [--preset P] [--set k=v ...]` | Add an instance |
| `jarvis setup set <instance> k=v ...` | Change options (`k=` removes one; `destinations.me=x` sets a map key) |
| `jarvis setup enable\|disable\|remove <instance>` | `remove` keeps a config backup |
| `jarvis setup secret <instance> [--wait]` | Let the user enter a secret |
| `jarvis setup discover <instance> [--apply]` | Probe the service and suggest options |
| `jarvis setup check [instance]` | Contact instances |
| `jarvis setup workflow <name> [--sources ...] [--since ...] [--until ...] [--deliver-to inst:dest]` | Workflow settings and where results go |
| `jarvis setup deliver <name> --to <inst>:<dest> --file <store>` | A delivery on its own |
| `jarvis setup schedule <workflow> --every 15m [--between 07:00-22:00] \| --at 10:00,14:00 [--days weekdays] [--agent pi] [--only-if-new] [--off]` | Run a workflow by itself: saves the schedule and installs a launchd, systemd or cron job |
| `jarvis setup mode suggest\|act` | `act` moves mail for real |
| `jarvis setup mcp [client]` | Registration commands, for doing it by hand |

- **Contracts.** Each provider type declares its fields, presets (Gmail, iCloud,
  Fastmail, ...) and, where possible, a `discover` step (IMAP finds its archive
  and junk folders). The agent learns them from `jarvis setup types`, so new
  types need no new setup code.
- **Many instances.** `mail.personal`, `mail.work` and `mail.icloud` can all be
  `imap`.
- **Jarvis writes the config,** not the agent. Comments are kept, every change is
  validated, and the old file goes to `~/.config/jarvis/.backups/`.
- **No restart needed.** A running server reloads the config when the file
  changes; if the new file doesn't load, it keeps the last good one.

## Secrets
`jarvis setup secret <instance>` prompts in a terminal. When an agent runs it,
it opens a one-time form on `127.0.0.1` instead and returns a URL for the agent
to pass on, with instructions such as where to create a Gmail app password. The
value goes to the OS keyring (macOS Keychain, Linux Secret Service) or, on
machines without one, to `~/.config/jarvis/.env` with mode 600. The config only
holds a reference (`keychain:jarvis/mail.personal` or `env:NAME`).

The form listens on the machine running Jarvis. If you set it up over SSH,
forward the port (`ssh -L <port>:127.0.0.1:<port> host`).

App passwords:
- Gmail: turn on 2-Step Verification, then https://myaccount.google.com/apppasswords
- iCloud: https://account.apple.com → Sign-In and Security → App-Specific Passwords
- Fastmail: Settings → Privacy & Security → Manage app passwords

## Scheduled runs
`jarvis setup schedule` installs one job per workflow, and the job only runs
`jarvis run <workflow>`:
- macOS: `~/Library/LaunchAgents/dev.jarvis.<workflow>.plist`
- Linux: `~/.config/systemd/user/jarvis-<workflow>.{service,timer}`, in the
  config's time zone, catching up after sleep. User timers run while you're
  logged in; `loginctl enable-linger` keeps them running when you're not.
- elsewhere: crontab lines tagged `# jarvis:<workflow>`; other lines are kept.

`jarvis run <workflow>` takes a lock (runs never overlap), checks for new items
first when `only_if_new` is set, starts the workflow's agent unattended, and
records the run (`runs/` and `logs/` in the state folder). `--dry-run` shows the
command without starting anything; `--force` runs even when nothing is new. The
job keeps the `PATH` from when it was scheduled, so the agent is found.

## By hand
Everything above works without an agent too:
`jarvis setup status`, then follow `next`. `jarvis providers` gives a readable
check, and `jarvis call gather workflow=morning` runs one tool (`key=value`,
`key=@file`, `key:=<json>`; errors come back as `{"ok": false, ...}`).
