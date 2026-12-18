# Setting up Jarvis

A person runs three things: `uv tool install`, `jarvis setup` and, once per
blog, `jarvis setup login`. The agent does the rest: the `jarvis` skill
installs and connects, the `configure` skill asks for your folders and blog and
saves them.

## 1. Install
```sh
brew install uv
uv tool install "git+ssh://git@github.com/mpzarde/jarvis.git"
jarvis setup
```
`jarvis setup` creates `~/.config/jarvis/config.toml` with your time zone,
connects every agent it finds (below), and prints a check of everything else.
Then restart your agents and ask one to "configure Jarvis": the `configure`
skill asks where your knowledge base and documents live and which blog to use,
saves the answers and fixes the rest (folders, kb links, Obsidian's template
folders). What's left is your blog login.

`jarvis setup doctor` checks this machine; `jarvis setup doctor --fix` repairs
what it can and installs missing tools. `uv tool upgrade jarvis` updates
Jarvis; run `jarvis connect` after.

## 2. Connect your agents
Jarvis is a local MCP server over stdio: each agent starts its own copy when it
needs it. Nothing runs in the background or listens on a port.
```sh
jarvis connect                  # every agent found
jarvis connect pi               # or one: claude (every Claude app), pi
```
| Agent | Server | Skills |
|---|---|---|
| Claude Code | installs the Jarvis plugin (below); if that fails, `claude mcp add --scope user` | the plugin; if it failed, links in `~/.claude/skills` |
| Claude desktop app | an entry in `claude_desktop_config.json` (backed up first) | the plugin zip, if you upload it (below) |
| pi | `pi mcp add jarvis --exposure direct` | links in `~/.agents/skills` |

`claude` and `claude-desktop` go together: naming either connects every Claude
app installed, then builds the plugin zip and says how to upload it. Uploading
is up to you.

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
starts the server through `.claude-plugin/serve.sh`, so a machine needs no
install step of its own: the first start installs uv (from astral.sh) if it's
missing and Jarvis (`uv tool install` from GitHub), and a start after the plugin
is updated upgrades Jarvis when the installed copy is older. A `jarvis` already
on the PATH that is as new as the plugin (e.g. one installed from a checkout) is
used as it is, and `jarvis serve` starts a config (as `jarvis setup init`) if
there is none, so the `configure` skill can take it from there. `JARVIS_SOURCE`
installs from somewhere else, e.g. a checkout. The first start takes a little
while; if the app gives up waiting, the next start finds Jarvis installed. Mac
and Linux only (it's a `sh` script); on Windows install Jarvis by hand. Restart
Claude Code after installing. Skills can be called by name, e.g.
`/jarvis:projects`, or just asked for in plain words.

`jarvis connect claude` installs it for you (from GitHub, or from this checkout
when run from one), and leaves it be once it's there; update it with
`claude plugin update jarvis@jarvis`. `jarvis --skill
<name>` prints a skill for any other client.

### Uploading the plugin to claude.ai
Skills reach the Claude desktop app (chat, Code tab, Cowork) only through your
claude.ai account. `jarvis connect claude` builds the zip for you; to build it
alone:
```
jarvis package                 # dist/ in a checkout, else ~/Downloads
```
Then, at claude.ai or in the desktop app: Customize > Plugins > Add > Upload
plugin, and turn it on. It syncs to your account as `jarvis@synced`. The skills
work everywhere. The `jarvis serve` tool (publish, settings, configure) installs
itself on first use (see above) and runs only where the app starts local commands: Claude Code and Cowork on this Mac,
not chat. `jarvis package` refuses a skill whose frontmatter claude.ai would
reject (only `name` and `description` are used here). Upload again after
changing a skill. If the marketplace plugin is installed too, Claude Code
loads both copies, so keep only one of them.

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
| `jarvis setup kb [vault]` | Create the knowledge-base vault (or add what it's missing) in the configured folder |
| `jarvis setup doctor [--fix]` | Check tools, agents, the kb, documents folders, Obsidian settings and blog logins; `--fix` repairs them |

Nobody edits the config by hand. Comments in it survive edits, and every
write leaves a timestamped backup.

## Settings
Settings the skills share live in the config, so every agent uses the same:
```toml
[kb]
root = "~/Documents/knowhow"       # the knowledge base
vault = "personal"                 # the personal vault: wiki, journal/, projects/

[documents]
root = "~/Library/Mobile Documents/com~apple~CloudDocs/Records"
areas = ["Tax", "Home", "Car", "Health", "Insurance", "Money", "Work", "Legal", "ID", "Purchases", "Other"]
```
Unset values have these defaults. The `configure` skill asks for them and
saves them with the `configure` tool, which refuses a knowledge base in a
cloud-synced folder, a relative path or a vault name that isn't kebab-case.
From a shell: `jarvis call settings`, `jarvis call configure vault=notes`.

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
| `settings()` | The knowledge base folder and vault, the documents folder and areas, the blogs, and `to_ask`: questions for anything not set up |
| `configure(kb_root, vault, records, areas, blog, ..., create_vault, fix)` | Save settings the user gave; only what's passed changes; the config is backed up first. `fix` then applies every automatic repair. Never a password or token |
| `publish(destination, title, body, draft)` | Post to a configured destination; `draft` saves it unlisted in the account. Returns the link |

`jarvis call <tool> key=value ...` runs a tool without an agent
(`key=@file` reads a file, `key:=<json>` is a JSON value).

## Safety
- `publish` reaches only destinations named in the config; the agent never
  supplies a URL, address or token.
- Nothing edits or deletes a post. Each post is logged to
  `~/.local/share/jarvis/published.jsonl`.
- Skills publish only when the user says to publish that exact text.
