# kb design

## Decisions
- **Karpathy LLM-wiki pattern.** The agent writes and maintains the wiki;
  the user adds sources and asks questions. `raw/` is immutable.
- **One vault per domain** (e.g. personal, a work org), so work and personal
  material never share a sync account or rules. Split only where the rules
  differ: links don't work across Obsidian vaults.
- **Root router at `~/Documents/knowhow`.** The user never picks a vault: asks search all
  vaults, and `inbox/` files are routed by each vault's Boundaries.
- **Root `CLAUDE.md` names no vaults.** It finds them by listing, so adding a
  vault never changes it.
- **Tooling lives in jarvis (`kb/`), not in a vault.** Vaults hold knowledge
  only. Folded in from the separate knowhow repo so there's one project to
  look after.
- **Obsidian Sync only, no git.** Vaults reach other devices by Sync. The
  earlier opt-in git mode (commit per operation, push and pull on request) is
  gone: two ways of moving the same files was more to think about than it was
  worth. History is Sync's per-file version history.
- **The user's own notes live in the vault, apart from the wiki.** `journal/`
  (daily notes) and `projects/` (one note per project: goal, why, done,
  milestones, progress log) are written by the user. The agent reads them,
  writes only when asked, never rewrites past entries, and ingests lasting
  things from them into the wiki like any source, leaving the notes in place.
- **Converting an existing vault copies, then ingests.** Its notes become
  `raw/` sources and the wiki is written from them, so workflows move to
  the kb instead of keeping two kinds of page. Copy only, never move or
  overwrite. Top-level folders are the unit of choice; the vault's top-level
  files are one more entry (non-recursive), so a cluttered root is easy to
  include or skip. The kb itself can't be a source. Ingest runs in batches
  of about 30 notes with check-ins, so a large vault isn't one giant run.
- **Same rules for every vault.** The folder name is the domain; no kinds or
  scope options. Domain detail, if needed, is a line in the vault's CLAUDE.md.
- **Route everywhere by default.** One global pointer to the kb root; opt out
  per session or per project (`kb: ignore <domain>`).
- **Handoff notes are project sources.** The handoff tool can keep its store
  in a vault (`handoffs/`: live, tool-owned) and files finished notes into
  `raw/handoffs/<project>/`, where the normal ingest finds them. Ingest keeps
  one `wiki/projects/` page per project, linked to the user's
  `projects/<name>.md` note when there is one.

## Open
- Skills are copied per vault, so they drift from templates and only show as
  slash commands inside a vault. Accepted for now; plain-language asks from
  `~/Documents/knowhow` cover it. Fix later: ship them in the Jarvis Claude
  Code plugin instead.
- Template changes don't reach existing vaults. Update those by hand, or add
  a sync/diff command later.
- Imported notes' `[[links]]` are remapped to wiki pages by the agent as it
  goes; a link to a note not yet ingested stays unlinked until it is.
- The import skill hard-codes the tooling path at setup; moving the jarvis
  repo means re-rendering or editing it.
- No whole-vault rollback; Sync's per-file history is all there is.
- Handoffs go to one vault. Routing work and personal projects to their own
  vaults (by repo owner, say) is the next step if both are used.
- The scripts are bash: macOS and Linux directly, Windows through WSL or Git
  Bash.
