---
name: configure
description: Set up or change the user's Jarvis settings by asking them - the knowledge base folder and personal vault, where documents are filed and their areas, and the write.as blog - and save the answers with Jarvis's configure tool so every skill and agent reuses them. Use when the user asks to configure or set up Jarvis, change a folder or path, add a blog, or when a skill finds a setting missing.
---

# Configure Jarvis

Settings live in Jarvis's config, not in skills, so Claude Code, the Claude
desktop app and pi all use the same ones. Read them with the `settings` tool;
save them with `configure`. (Without the tools: `jarvis call settings` and
`jarvis call configure key=value ...` from a shell.)

## 1. See what's set
Call `settings`. Each value says whether it came from the config or is a
default, and whether the folder exists. `to_ask` lists what's still open, each
with a question. If the user asked to change one thing, do only that.

## 2. Ask, a few at a time
Go through `to_ask` (or what the user wants to change) in plain words. Offer
the default and say what it's for; accept "the default" or a short answer.
Check a folder exists before suggesting it. Never invent a path or a name.

- **Knowledge base folder** (`kb_root`): where the vaults live. Not in an
  iCloud- or Dropbox-synced folder: vaults use Obsidian Sync.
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
values that change. It validates them (and refuses with a reason you pass
on), backs up the config, and returns the settings afterwards.

## 4. Finish what the tool can't
- **Blog login:** Jarvis never takes a password or token. Pass on the
  `tell_user` from the result: the user runs `jarvis setup login publish.blog`
  in a terminal (in Claude Code: `! jarvis setup login publish.blog`). Then
  `settings` shows `logged_in: true`.
- **Obsidian:** after creating a vault, tell the user to open it in Obsidian
  (Open folder as vault), add it to Obsidian Sync, and set Templates' folder to
  `templates` (Daily notes: folder `journal`, format `YYYY-MM-DD`).
- **Other machines:** settings are per machine. On another one, run this skill
  again; the vault arrives by Obsidian Sync and `create_vault` only adds what
  it's missing.

## Rules
- Ask before saving; save only what the user said.
- Nothing is deleted: changing a folder doesn't move or remove files. If the
  user moves their knowledge base or documents, they move the files; then
  update the setting.
- Never put a password, token or account number in a setting.
