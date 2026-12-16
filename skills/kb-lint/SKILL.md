---
name: kb-lint
description: Health check of a knowledge-base vault (broken links, orphans, duplicates, contradictions, missing sources). Use when the user asks for a lint, cleanup, or health check, or on a schedule.
---
The vaults are in `kb.root.path` from Jarvis's `settings` tool (`kb.vaults`
lists them; shell: `jarvis call settings`). Ask which vault if there's more
than one. Follow its `CLAUDE.md`.

Check and report, then fix only what the user approves:
1. Broken `[[wikilinks]]` and orphan pages (nothing links to them).
2. Pages missing from their topic `index.md`, or index lines with no page.
3. Near-duplicate pages that should merge.
4. Contradictory claims between pages.
5. Pages with no `sources:` or stale `updated:` dates.
6. Clusters of 3+ related pages in `wiki/general/` that could become a topic.
7. Raw files never ingested.
8. Leave `journal/`, `projects/` and `templates/` out of checks 1–6: they're
   the user's notes, not wiki pages. Do report wiki links to them that
   are broken.
Report as a short list grouped by type. After approved fixes: log.
