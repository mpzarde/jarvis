---
name: import
description: Convert an existing notes vault (e.g. Obsidian) or notes folder into this kb vault. Copies the folders {{KB_USER}} picks into raw/, then ingests them in batches. Use when {{KB_USER}} asks to import, convert, or migrate a vault or notes folder.
---
Non-destructive: the original is only read, never changed, and nothing already
in this vault is overwritten. The tool is `{{KNOWHOW}}/bin/kb-import.sh`.

1. **Scan**: `kb-import.sh scan <path>`. Show the table. `(root)` is only the
   files at the top of the vault, not its subfolders. Dot-folders (`.obsidian`,
   `.trash`) are never imported. The IMPORTED column shows folders already copied.
2. **Ask** which entries to include. Help {{KB_USER}} choose:
   - Peek at a few notes per folder. Flag folders that look like another
     domain (name the vault that fits, or suggest a new one) and ones that
     look like templates or tool config.
   - Flag large folders (attachments especially): Obsidian Sync carries
     them to every device.
3. **Copy**: `kb-import.sh copy <path> {{NAME}} <folder>...` (`.` for root).
   Files land in `raw/<vault-name>/<folder>/` (root files in `_root/`).
   Log `YYYY-MM-DD | import | <src>: <folders>`.
4. **Ingest one entry at a time** with `/ingest`, naming its `raw/` folder.
   In batches of about 30 notes: after each, report progress and what's left,
   and ask before going on. When converting notes:
   - They're sources: write wiki pages from them under the page rules,
     citing `(raw/<vault-name>/<folder>/<note>.md)`.
   - Carry useful tags and frontmatter over into the page's `tags`.
   - Their `[[links]]` point at other notes: link to the wiki pages that
     cover those notes, once they exist.
   - Attachments stay in `raw/`; link them from pages where they help.
5. **When done**, list each entry: copied, ingested, or still to do. Remind
   {{KB_USER}} the original is untouched; keep it, archive it, or delete it.
