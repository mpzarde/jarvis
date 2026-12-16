---
name: kb-ingest
description: Ingest sources into the user's knowledge base - files in a vault's raw/ folder or in the kb inbox/ - writing and linking wiki pages. Use when the user says ingest, add this to the kb, file this, or ingest the inbox.
---
The knowledge base is `kb.root.path` from Jarvis's `settings` tool (shell:
`jarvis call settings`; without Jarvis, the folder named under "Knowledge base"
in `~/.claude/CLAUDE.md`), one vault per domain.
Follow the root `CLAUDE.md` there (which vault, the inbox) and the vault's own
`CLAUDE.md` (page rules, topics, projects, boundaries). Paths below are inside
the vault.

1. Find the sources: files the user named, files in the kb `inbox/` (route
   each to a vault's `raw/` first, as the root `CLAUDE.md` says), or files in
   `raw/` not yet listed in any page's `sources:` frontmatter. If that's more
   than about 30 files (e.g. after an import), do one batch, then report
   what's left and ask.
2. Read each source. Summarize its key claims, entities, and concepts.
   Convert .docx, .epub, .html and similar with `pandoc`, and large or scanned
   PDFs with `pdftotext`. If the tool isn't installed, skip that file, say so,
   and suggest the install (`brew install pandoc` / `brew install poppler`).
   Handoff notes (`raw/handoffs/`): update the project's page in
   `wiki/projects/` instead, as the vault's `CLAUDE.md` § Projects says,
   oldest note first; then go on to any concepts worth their own page.
3. For each concept or entity: update the existing page if one exists,
   otherwise create a page in the right topic folder (or `wiki/general/`).
4. Add `[[wikilinks]]` both ways between related pages.
5. Update the topic `index.md` and, if topics changed, the top-level `index.md`.
6. Append to `log.md`.
7. Report back in a few lines: pages created, pages updated, anything unclear.
