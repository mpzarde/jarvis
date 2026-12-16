---
name: kb-ask
description: Answer a question from the user's knowledge base (LLM-maintained Obsidian wikis) and optionally file the answer back. Use when the user asks what they know about something, what the kb or wiki says, where they put something, or where a project stands.
---
The knowledge base is `kb.root.path` from Jarvis's `settings` tool (shell:
`jarvis call settings`; without Jarvis, the folder named under "Knowledge base"
in `~/.claude/CLAUDE.md`). Follow its root
`CLAUDE.md` (which vaults, ignored domains) and each vault's own `CLAUDE.md`.

1. In each vault, read `index.md`, pick the relevant topic(s), read their
   `index.md`, then the pages. If the indexes don't answer it, search the
   vaults' `wiki/` and `raw/` (text and file names) before saying it isn't there.
   For "what's the state of <project>" or "where was I on <project>": read
   its note in `projects/`, its page in `wiki/projects/` and any open notes
   for it in `handoffs/` (`status: open`, matching `repo:`); the open notes
   are newest.
2. Answer concisely, citing pages with the vault prefix (`personal/wiki/...`).
   Say when the answer draws on more than one vault.
3. State any gaps: what the knowledge base doesn't cover.
4. If the answer is a useful synthesis, offer to save it as a new page in one
   vault. On yes: create it under that vault's rules, link it, update
   indexes, and log.
