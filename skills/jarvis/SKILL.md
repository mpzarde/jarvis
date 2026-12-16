---
name: jarvis
description: Install, set up and check Jarvis, the user's personal system for Claude Code - its skills, knowledge-base tooling and the small local server with the publish tool. Use when the user asks to install or configure Jarvis, add or fix a blog destination, set up the knowledge base on a new machine, or check that Jarvis works.
---

# Jarvis

Jarvis is the user's personal system for Claude Code:
- **Skills** (this plugin): `projects`, `journal`, `blog`, `documents`,
  `weekly-review`, and this one.
- **Knowledge base tooling** in the repo's `kb/` folder: vault setup and import.
- **A small local MCP server** with two tools: `destinations` and `publish`
  (posts to write.as or a WriteFreely blog).

Other things come from elsewhere; don't look for them in Jarvis:
- Calendars, Reminders, iCloud Drive, Photos and iCloud Mail: the iCloud MCP
  Bridge connector.
- Gmail and Google Calendar: Claude's own connectors.
- Morning brief, reminders and mail tidying: Duet.

Configure Jarvis with `jarvis setup` commands. Never edit its config file by
hand. Every `jarvis setup <action>` prints JSON with a `next` list: follow it.

## 1. Install
```bash
jarvis --version
```
If that fails, install it with uv (if uv is missing: `brew install uv`, or see
https://docs.astral.sh/uv/):
```bash
uv tool install "git+ssh://git@github.com/mpzarde/jarvis.git"
jarvis setup            # creates ~/.config/jarvis/config.toml
```
Then connect the agents the user wants (ask which):
```bash
jarvis connect                  # every agent found: claude, claude-desktop, pi
jarvis connect pi               # or just one
```
`connect claude` installs the Jarvis plugin (server plus every skill);
`connect pi` registers the server and links the skills. Run `jarvis connect`
again after `uv tool upgrade jarvis`. Each agent starts its own copy of the server; nothing runs in the background.
Restart the agent to see the new tools. The Claude desktop app gets the tools
but not the skills.

## 2. Where things stand
```bash
jarvis setup status
```
`retired` lists sections of the older server (mail, store, deliver, workflow,
mode, ...) that are now ignored. Offer to remove each with
`jarvis setup remove <name>`; a backup of the config is kept.

## 3. Add a blog destination
Ask for the blog's alias (the part after write.as/) and whether it has a
custom domain. Then:
```bash
jarvis setup add publish.blog --type writeas --preset write.as --set collection=<alias>
jarvis setup set publish.blog blog_url=https://blog.example.com   # custom domain only
```
For a WriteFreely server use `--preset writefreely --set site=https://...`.
Pick short names the user will recognize; several blogs can sit side by side
(`publish.fiction`, `publish.notes`).

## 4. The token: the user logs in, you never see it
Never ask for a password or token in the chat, and never put one on a command
line. Tell the user to run this in a terminal themselves (in Claude Code they
can type `! jarvis setup login publish.blog`):
```bash
jarvis setup login publish.blog
```
It asks for the user name and password, trades them for an access token,
keeps only the token in the keyring, and forgets the password.
(`jarvis setup secret <instance>` opens a one-time local form instead, for a
token the user already has.)

## 5. Check
```bash
jarvis setup discover publish.blog --apply   # finds the blog if the account has one
jarvis setup check
```
Fix what `check` reports, then check again. The running server picks up
config changes on its next tool call.

## 6. Knowledge base on a new machine
Vaults arrive by Obsidian Sync, but Sync skips dotfiles. After Sync has
brought a vault in, run from the jarvis repo:
```bash
kb/bin/setup-kb.sh personal
```
It adds the vault's `.claude/skills/`, the router `CLAUDE.md` and a pointer in
`~/.claude/CLAUDE.md`; it never overwrites a file. See `kb/README.md`.

## Using the tools from a shell (last resort)
If the `publish` tool is missing from your tool list:
```bash
jarvis call destinations
jarvis call publish destination=publish.blog title="My post" body=@/path/post.md draft:=true
```
`key=value` is a string, `key=@file` reads a file, `key:=<json>` is a JSON value.

## Rules
- Publish only what the user said to publish. Nothing is edited or deleted.
- Supported APIs only: no private APIs, no scraping, no stored main passwords.
- Secrets live in the keyring (or `~/.config/jarvis/.env`), never in the config.
