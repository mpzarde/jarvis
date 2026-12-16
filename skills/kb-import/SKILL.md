---
name: kb-import
description: Convert an existing notes vault (e.g. Obsidian) or notes folder into a knowledge-base vault. Copies the folders the user picks into the vault's raw/, then ingests them in batches. Use when the user asks to import, convert, or migrate a vault or notes folder into the kb.
---
Non-destructive: the original is only read, never changed, and nothing already
in a vault is overwritten. Anything inside the kb folder can't be imported.

The kb root is `kb.root.path` from Jarvis's `settings` tool (shell: `jarvis
call settings`). The tool is `kb-import.sh`, found through the root's
`CLAUDE.md` symlink into Jarvis's kb tooling:
`"$(dirname "$(readlink <kb root>/CLAUDE.md)")/../../bin/kb-import.sh"`.

1. **Scan**: `kb-import.sh scan <path>`. Show the table. `(root)` is only the
   files at the top of the vault, not its subfolders. Dot-folders (`.obsidian`,
   `.trash`) are never imported. The IMPORTED column shows folders already copied.
2. **Ask** which entries to include and which vault each goes to (suggest one
   from a few sample notes; if none fits, offer `jarvis setup kb <name>`). Help
   the user choose:
   - Peek at a few notes per folder. Flag folders that look like another
     domain and ones that look like templates or tool config.
   - Flag large folders (attachments especially): Obsidian Sync carries
     them to every device.
3. **Copy**: `kb-import.sh copy <path> <vault> <folder>...` (`.` for root).
   Files land in `raw/<source-name>/<folder>/` (root files in `_root/`).
   Log `YYYY-MM-DD | import | <src>: <folders>` in the vault's `log.md`.
4. **Ingest one entry at a time** with the `kb-ingest` skill, naming its
   `raw/` folder. In batches of about 30 notes: after each, report progress
   and what's left, and ask before going on. When converting notes:
   - They're sources: write wiki pages from them under the page rules,
     citing `(raw/<source-name>/<folder>/<note>.md)`.
   - Carry useful tags and frontmatter over into the page's `tags`.
   - Their `[[links]]` point at other notes: link to the wiki pages that
     cover those notes, once they exist.
   - Attachments stay in `raw/`; link them from pages where they help.
5. **When done**, list each entry: copied, ingested, or still to do. Remind
   the user the original is untouched; keep it, archive it, or delete it.
