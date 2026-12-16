# Setting up Jarvis

A person runs three things: `uv tool install`, `jarvis setup` and, once per
blog, `jarvis setup login`. Claude does the rest through the `jarvis` skill.

## 1. Install
```sh
uv tool install "git+ssh://git@github.com/mpzarde/jarvis.git"
jarvis setup
```
`jarvis setup` creates `~/.config/jarvis/config.toml` with your time zone and
prints what to do next. `uv tool upgrade jarvis` updates it.

## 2. Connect your agents
Jarvis is a local MCP server over stdio: each agent starts its own copy when it
needs it. Nothing runs in the background or listens on a port.
```sh
jarvis connect                  # every agent found
jarvis connect pi               # or one: claude, claude-desktop, pi
```
| Agent | Server | Skills |
|---|---|---|
| Claude Code | installs the Jarvis plugin (below); if that fails, `claude mcp add --scope user` | the plugin; if it failed, links in `~/.claude/skills` |
| Claude desktop app | an entry in `claude_desktop_config.json` (backed up first) | not loaded by its chat |
| pi | `pi mcp add jarvis --exposure direct` | links in `~/.agents/skills` |

The server is registered by its full path, since apps opened from the Dock
don't see `~/.local/bin`. A same-named entry or skill that isn't Jarvis's is
left alone unless `--force`, which moves it aside. Running `connect` again is
safe: it refreshes the links, adds skills a new version brought and removes
links to skills it dropped. Run it after `uv tool upgrade jarvis`. Restart the
agent after connecting. To undo: `pi mcp remove jarvis`, `claude mcp remove --scope user
jarvis`, or delete the `jarvis` entry in the desktop app's config.

### The Claude Code plugin
```
/plugin marketplace add mpzarde/jarvis        # or the path of a local checkout
/plugin install jarvis@jarvis
```
The plugin (`.claude-plugin/plugin.json`) brings every skill in `skills/` and
starts the server with `jarvis serve`, so the `jarvis` command must be on the
PATH. Restart Claude Code after installing. Skills can be called by name, e.g.
`/jarvis:projects`, or just asked for in plain words.

`jarvis connect claude` installs it for you (from GitHub, or from this checkout
when run from one), and leaves it be once it's there; update it with
`claude plugin update jarvis@jarvis`. `jarvis --skill
<name>` prints a skill for any other client.

## 3. Setup commands
Every `jarvis setup <action>` prints JSON with a `next` list.

| Command | Does |
|---|---|
| `jarvis setup status [--check]` | What's configured, missing secrets, retired sections, next steps |
| `jarvis setup types [publish]` | Provider types and their setup contracts (fields, presets) |
| `jarvis setup add publish.<name> --type writeas --preset write.as --set collection=<alias>` | Add a destination |
| `jarvis setup set <instance> key=value ...` | Change options (an empty value removes one) |
| `jarvis setup enable\|disable <instance>` | Switch one on or off |
| `jarvis setup remove <instance or retired name>` | Remove it; the old config is kept in `.backups/` |
| `jarvis setup login <instance>` | In a terminal: trade a user name and password for a token |
| `jarvis setup secret <instance> [--wait]` | Enter a secret in a hidden prompt or a one-time local form |
| `jarvis setup discover <instance> [--apply]` | Ask the service for settings (e.g. the blog's alias) |
| `jarvis setup check [instance]` | Contact each destination |

Nobody edits the config by hand. Comments in it survive edits, and every
write leaves a timestamped backup.

## Secrets
- `jarvis setup login` asks for the user name and password in the terminal,
  trades them for an access token, stores only the token and forgets the
  password. It refuses to run without a terminal, so the password never
  passes through an agent. In Claude Code: `! jarvis setup login publish.blog`.
- `jarvis setup secret` is for a token the user already has: a hidden prompt
  in a terminal, otherwise a one-time form on `127.0.0.1` whose URL the agent
  passes on. The agent never sees the value.
- Values go to the OS keyring; without a usable keyring, to
  `~/.config/jarvis/.env` (mode 600). The config holds only references
  (`keychain:jarvis/publish.blog.token` or `env:NAME`).

## Tools
| Tool | Does |
|---|---|
| `destinations(check)` | The configured publish destinations and their status |
| `publish(destination, title, body, draft)` | Post to a configured destination; `draft` saves it unlisted in the account. Returns the link |

`jarvis call <tool> key=value ...` runs a tool without an agent
(`key=@file` reads a file, `key:=<json>` is a JSON value).

## Safety
- `publish` reaches only destinations named in the config; the agent never
  supplies a URL, address or token.
- Nothing edits or deletes a post. Each post is logged to
  `~/.local/share/jarvis/published.jsonl`.
- Skills publish only when the user says to publish that exact text.
