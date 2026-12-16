# {{TITLE}}

This folder is {{OWNER}}, built on Karpathy's LLM-wiki
pattern. You (the agent) maintain the wiki. {{KB_USER}} adds sources and asks
questions, and rarely edits wiki pages directly. It reaches other devices by
Obsidian Sync; there is no git here.

## Layout
- `raw/`         Sources {{KB_USER}} drops in (web clips, notes, PDFs, transcripts).
                 Never edit or delete anything here.
- `wiki/`        Your pages. One folder per topic, each with its own `index.md`.
- `wiki/general/` Catch-all for material with no clear topic yet.
- `index.md`     Top-level map: one line per topic folder, with a short summary.
- `log.md`       Append-only record of every operation.
- `journal/`     {{KB_USER}}'s daily notes (`YYYY-MM-DD.md`), if this vault keeps
                 them. See Your folders.
- `projects/`    {{KB_USER}}'s project notes, one per project. See Your folders.
- `templates/`   Obsidian templates for new journal entries and project notes
                 (Templates core plugin; set its folder to `templates`). Not
                 sources or pages: don't ingest or lint them.
- `handoffs/`    Live notes from the handoff tool (work passed between machines
                 and agents), if it keeps its store here. Not sources: never edit,
                 move or ingest them; handoff manages them.
- `raw/handoffs/` Finished handoff notes, filed by `handoff done`, by project.
                 Sources like any other; see Projects.

## Page rules
- One concept, entity, or question per page. Filenames in kebab-case.
- Frontmatter on every page:
  ```
  ---
  title:
  tags: []
  sources: []    # raw/ files this page draws on
  created: YYYY-MM-DD
  updated: YYYY-MM-DD
  ---
  ```
- Link related pages with Obsidian `[[wikilinks]]`. Prefer updating an
  existing page over creating a near-duplicate.
- Cite the raw source inline for factual claims, as `(raw/file.md)`, adding a
  section or page number for PDFs (`(raw/file.pdf, p. 4)`). Mark your own
  inferences as such.
- If a new source contradicts an existing page, don't overwrite. Flag the
  conflict on the page, cite both sources, and tell {{KB_USER}}.
- Keep pages concise.

## Topics
- Put a page in an existing topic folder when it fits; otherwise `wiki/general/`.
- When 3+ related pages accumulate in `general/`, propose a new topic folder.
  Ask before creating it, then move the pages and fix links.
- Every topic folder has an `index.md` listing its pages, one line each.
- Keep the top-level `index.md` in sync with the topic folders.

## Your folders
`journal/` and `projects/` are written by {{KB_USER}}, not by you.
- Read them freely. Write only when {{KB_USER}} asks: append to today's
  journal entry, or update a project note. Never rewrite or delete past
  entries.
- They aren't `raw/` sources and aren't wiki pages: don't move them, and lint
  doesn't check them against the page rules.
- Ingest from them when asked (e.g. a weekly look back): lasting things
  (decisions, people, ideas) become or update wiki pages, citing the note as
  `(journal/2026-12-13.md)`. The note itself stays where it is.
- A project note (`projects/<name>.md`) holds the goal, why it matters, what
  done looks like, milestones and a progress log. Its page in `wiki/projects/`,
  if handoff notes made one, links to it.

## Projects
Handoff notes (`raw/handoffs/<project>/<id>.md`) are working notes about
{{KB_USER}}'s projects: goal, state, decisions, next steps. Their frontmatter
has `repo:` (the project), `branch:`, `created:` and `picked_up:`.
- The first handoff note creates the `wiki/projects/` topic folder (its
  `index.md`, and a line in the top-level `index.md`) without asking.
- Keep one page per project in `wiki/projects/`, named after the last part of
  `repo:` (owner and name if two would clash), with `repo:` in its frontmatter.
  Sections: What it is · Current state · Decisions · Open questions · History.
- Current state comes from the newest note, dated, with its branch. Decisions
  accumulate, dated, with the why and what was ruled out. When a later note
  changes a decision, mark the old one superseded; that isn't a conflict.
- History: one line per note: date, branch, title, `(raw/handoffs/...)`.
- Leave out commands, file paths and next steps that no longer matter once
  the work moved on; keep what someone would want months later.

## Operations
Operations are skills in the Jarvis plugin for Claude Code (`kb-ingest`,
`kb-ask`, `kb-lint`, `kb-import`); this file holds the rules they follow.
- **Ingest**: see the `kb-ingest` skill.
- **Ask**: read `index.md` → topic `index.md` → pages. Answer from the wiki,
  citing pages. If the wiki lacks the answer, say so before using outside
  knowledge. Offer to file useful answers back as a page. For the state of a
  project, also read its open notes in `handoffs/` (`status: open`), which
  are newer than the wiki, and say which you used.
- **Lint**: see the `kb-lint` skill.
- **Import**: see the `kb-import` skill. Converts an existing notes vault.
- After each operation: append one line to `log.md`
  (`YYYY-MM-DD | op | summary`), where `op` is one of `setup`, `ingest`,
  `ask`, `lint`, `import`, or `journal`, `projects` for writes to those
  folders.
- History is Obsidian Sync's version history, per file. Before changing a
  page in a big way, say what will change.

## Boundaries
- This vault holds {{DOMAIN}} material only. Before writing any page from a
  source, check that it fits. If it looks like it belongs to another domain,
  stop and ask.
- Each page lives in one vault. Don't link or copy pages into other vaults.
- No credentials, account numbers, or ID numbers in any page. Run the same
  pre-write check for these; leave them out or ask.
- When unsure about structure or placement, ask.
