---
name: configure
description: Set up or change the user's Jarvis settings by asking them - the knowledge base folder and personal vault, where documents are filed and their areas, and the write.as blog - save the answers with Jarvis's configure tool, and fix everything else Jarvis needs on this machine (agents, kb links, folders, Obsidian settings, PDF tools). Use when the user asks to configure, set up or check Jarvis, change a folder or path, add a blog, or when a skill finds a setting missing.
---

# Configure Jarvis

Settings live in Jarvis's config, not in skills, so Claude Code, the Claude
desktop app and pi all use the same ones. Read them with the `settings` tool;
save them with `configure`. (Without the tools: `jarvis call settings` and
`jarvis call configure key=value ...` from a shell.)

Do the setup through these tools, not by hand: don't create folders, edit
`~/.claude/CLAUDE.md`, write Obsidian settings or run installs yourself. If
something is missing that the tools can't do, say so (it's a gap in Jarvis).

## 1. See what's set
Call `settings`. Each value says whether it came from the config or is a
default, and whether the folder exists. `to_ask` lists what's still open, each
with a question; `problems` lists what's wrong on this machine, each with its
fix. If the user asked to change one thing, do only that.

Before asking, look at what's already there and suggest it: an Obsidian vault
in `~/Documents` (a folder with `.obsidian/`) is likely the knowledge base; an
iCloud Drive `Documents` folder is a good home for `Records`.

## 2. Ask, a few at a time
Go through `to_ask` (or what the user wants to change) in plain words. Offer
the default and say what it's for; accept "the default" or a short answer.
Check a folder exists before suggesting it. Never invent a path or a name.

- **Knowledge base folder** (`kb_root`): where the vaults live. Not in an
  iCloud- or Dropbox-synced folder: vaults use Obsidian Sync, either each
  vault (e.g. `personal/`) as its own Obsidian vault, or the whole kb folder
  as one synced vault with the domain vaults as subfolders. Both work.
- **Personal vault** (`vault`): lowercase-kebab name, e.g. `personal`. It
  holds the wiki, `journal/` and `projects/`. If it doesn't exist, ask whether
  to create it (`create_vault: true`).
- **Documents folder** (`records`): where documents are filed. Default: a
  `Records` folder in iCloud Drive.
- **Document areas** (`areas`): the subfolders, e.g. Tax, Home, Car, Health,
  Insurance, Money, Work, Legal, ID, Purchases, Other. Ask which to keep, drop
  or add.
- **Blog** (`blog`): the write.as alias (the part after write.as/); a short
  name if they have more than one blog (`blog_name`); `blog_url` only for a
  custom domain; `blog_site` only for a WriteFreely server.

## 3. Confirm, then save
Read the answers back in a short list. On yes, call `configure` with only the
values that change, plus `fix: true`. It validates them (and refuses with a
reason you pass on), backs up the config, then applies every automatic fix:
connects the agents found, links the kb router (or updates a synced copy of
it that's out of date, keeping a backup) and updates the pointer in
`~/.claude/CLAUDE.md`, creates the documents folder and its `Inbox`, and sets
Obsidian's Templates and Daily notes folders when Obsidian has none yet. It
returns what it fixed and what's left.

With nothing to change, `configure` with only `fix: true` repairs a machine
(e.g. after Obsidian Sync brought the vault to a new one).

## 4. Finish what the tool can't
- **Installs** (`to_run`, e.g. `brew install poppler pandoc`): ask, then run
  the command, or have the user run `jarvis setup doctor --fix` in a terminal.
- **Blog login:** Jarvis never takes a password or token. Pass on the
  `tell_user` from the result: the user runs `jarvis setup login publish.blog`
  in a terminal (in Claude Code: `! jarvis setup login publish.blog`). Then
  `settings` shows `logged_in: true`.
- **Obsidian:** a new vault still has to be opened in Obsidian (Open folder as
  vault) and added to Obsidian Sync by the user. If Obsidian was open while
  its settings were written, tell the user to reload it (Command palette →
  Reload app without saving).
- **Other machines:** settings are per machine. On another one, run this skill
  again; the vault arrives by Obsidian Sync, and `fix: true` does the rest.

## Rules
- Ask before saving; save only what the user said.
- Nothing is deleted: changing a folder doesn't move or remove files. If the
  user moves their knowledge base or documents, they move the files; then
  update the setting.
- Never put a password, token or account number in a setting.
