---
name: jarvis
description: Install, set up and check Jarvis, the user's personal system for Claude Code - its skills, knowledge-base tooling and the small local server with the publish tool. Use when the user asks to install or configure Jarvis, add or fix a blog destination, set up the knowledge base on a new machine, or check that Jarvis works.
---

# Jarvis

Jarvis is the user's personal system for Claude Code:
- **Skills** (this plugin): `projects`, `journal`, `blog`, `500px`, `documents`,
  `weekly-review`, and this one.
- **Knowledge base tooling** in the repo's `kb/` folder: vault setup and import.
- **A small local MCP server** with three tools: `settings` and `configure`
  (the user's folders and blogs, shared by every skill and agent) and `publish`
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
Where the Jarvis plugin is on (Claude Code, or the desktop app with the zip
uploaded), its server installs Jarvis by itself on first start, at
`~/.local/bin/jarvis`, so look there too before installing. If that fails,
install it with uv (if uv is missing: `brew install uv`, or see
https://docs.astral.sh/uv/), then run `jarvis setup`:
```bash
uv tool install "git+ssh://git@github.com/mpzarde/jarvis.git"
jarvis setup
```
`jarvis setup` creates the config, connects every agent it finds (Claude
Code through the Jarvis plugin, the Claude desktop app, pi with the skills)
and prints a check of everything else. Then restart the agents and follow the
`configure` skill: it asks for the folders and blog and fixes the rest through
Jarvis's tools. `jarvis setup doctor` re-checks; `--fix` repairs (and installs
missing tools) from a terminal. `jarvis connect <agent>` connects one agent;
`claude` means every Claude app installed.

Connecting a Claude agent also builds a plugin zip (`jarvis package` builds it
alone) and prints where it is. Offer the upload, don't push it: at claude.ai
or in the desktop app, Customize > Plugins > Add > Upload plugin, then turn it
on. That is the only way the skills reach the desktop app's chat, Code tab and
Cowork. Jarvis's tools run only where the app starts local commands (Claude
Code and Cowork on this computer, plus desktop chat through its config entry).
If Claude Code has both the marketplace plugin and the uploaded one, suggest
keeping one.

## 2. Where things stand
```bash
jarvis setup status
```
`retired` lists sections of the older server (mail, store, deliver, workflow,
mode, ...) that are now ignored. Offer to remove each with
`jarvis setup remove <name>`; a backup of the config is kept.

## 3. Settings: folders and blogs
Use the `configure` skill: it asks the user for the knowledge base folder and
vault, the documents folder and areas, and the blog, and saves them with the
`configure` tool. By hand, the same blog setup is:
```bash
jarvis setup add publish.blog --type writeas --preset write.as --set collection=<alias>
```
Several blogs can sit side by side (`publish.fiction`, `publish.notes`).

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

## 6. Settings and the knowledge base
Folders (knowledge base, vault, documents) and blogs are settings: use the
`configure` skill, which asks the user and saves them with the `configure`
tool. To create the vault, or set up one Obsidian Sync brought to a new
machine:
```bash
jarvis setup kb            # the configured vault; or: jarvis setup kb <name>
```
It adds the router `CLAUDE.md`, the vault's files and templates, and a pointer
in `~/.claude/CLAUDE.md`; it never overwrites a file.

## Using the tools from a shell (last resort)
If the `publish` tool is missing from your tool list:
```bash
jarvis call settings
jarvis call publish destination=publish.blog title="My post" body=@/path/post.md draft:=true
```
`key=value` is a string, `key=@file` reads a file, `key:=<json>` is a JSON value.

## Rules
- Publish only what the user said to publish. Nothing is edited or deleted.
- Supported APIs only: no private APIs, no scraping, no stored main passwords.
- Secrets live in the keyring (or `~/.config/jarvis/.env`), never in the config.
