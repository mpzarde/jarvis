# kb: the knowledge base

Tools to set up a Claude-maintained knowledge base: LLM wikis (Karpathy
pattern) split into domain-segregated vaults, with one place to ask across them.
Formerly the separate `knowhow` repo.

- **Vaults** hold one domain each (personal, a work org, family history...),
  each with its own rules. They reach your other devices by Obsidian Sync.
- **Claude maintains the wiki.** You drop sources in; Claude writes and links
  the pages and cites sources.
- **Your own notes live alongside.** A vault can hold your journal
  (`journal/`) and project notes (`projects/`). Claude reads them, writes only
  when you ask, and ingests lasting things into the wiki.
- **One entry point.** From `~/Documents/knowhow` you ask across every vault,
  and files you drop in `inbox/` are routed to the right vault.

```
~/Documents/knowhow/
  CLAUDE.md -> <jarvis>/kb/templates/root/CLAUDE.md   # router
  inbox/                                          # drop new sources here
  personal/                                       # a vault
    CLAUDE.md                                     # the vault's rules
    raw/                                          # sources, never edited
    wiki/                                         # Claude's pages, by topic
    journal/  projects/                           # your notes (optional)
    templates/                                    # Obsidian templates for them
    index.md  log.md                              # map, history
  acme/                                           # another domain
```

## Getting started

**Prerequisites.** The script checks these first. It stops before changing
anything if a required one is missing, and prints install commands
(Homebrew or apt) for anything recommended.

| | Needed for |
|---|---|
| perl | required: fills in templates (built into macOS) |
| pandoc | recommended: converts .docx, .epub, .html and other non-text sources for ingest |
| pdftotext (poppler) | recommended: large or scanned PDFs |
| [Claude Code](https://claude.com/claude-code), CLI or Claude desktop app | needed to use the kb, not to set it up |
| [Obsidian](https://obsidian.md) with Obsidian Sync | browsing, writing your own notes, other devices |

1. **Create your first vault**
   ```
   <jarvis>/kb/bin/setup-kb.sh personal
   ```
   This creates `~/Documents/knowhow` with the router and `inbox/`, creates
   `~/Documents/knowhow/personal`, and adds a pointer to `~/.claude/CLAUDE.md`
   so Claude checks the kb from any project.
2. **Add it to Obsidian Sync**: Obsidian → Open folder as vault, then turn on
   Sync for it. Or open the whole kb folder as one vault and sync that: the
   domain vaults are then its subfolders.
3. **Add a source.** Drop a file (PDF, doc, note, web clip) in `~/Documents/knowhow/inbox/`.
4. **Ingest it**
   ```
   cd ~/Documents/knowhow && claude
   > ingest the inbox
   ```
   Claude picks the vault, moves the file to that vault's `raw/`, writes the
   pages and updates the indexes.
5. **Ask.** In the same session: `> what do I know about <topic>?` or
   `> where did I put <thing>?` You don't need to know which vault it's in:
   Claude searches all of them and says where the answer came from.

Check a vault's health now and then: in Claude Code, "lint my personal vault"
(the `kb-lint` skill).

## Converting an existing vault

Already keep notes in Obsidian (or any folder of notes)? Bring them over:
```
cd ~/Documents/knowhow && claude
> convert ~/Documents/MyVault
```
1. Claude scans it and shows each top-level folder (notes, docs, media,
   size, newest file, whether it's already imported). Files at the top of
   the vault are one entry, `(root)`, without its subfolders. Dot-folders
   like `.obsidian` are skipped.
2. You pick the folders, and which vault each goes to.
3. They're **copied** into that vault's `raw/<vault-name>/<folder>/`. The
   original is never changed and nothing in the kb is overwritten, so it's
   safe to re-run.
4. Claude ingests one folder at a time, in batches of about 30 notes,
   checking in between. Your notes become sources; the wiki is written
   from them, citing back to each note.

The `kb-import` skill does this; the scan and copy are `jarvis kb import
scan|copy` (which runs `bin/kb-import.sh` on your kb folder) if you want to run
them yourself.

## Adding a domain

```
setup-kb.sh acme
```
The folder name is the domain. Every vault gets the same rules: it holds only
its own domain's material, and Claude asks when a source looks like it belongs
elsewhere. Nothing else to configure; the router finds new vaults by listing
`~/Documents/knowhow`.

To give Claude a clearer picture of a domain, add a line under Boundaries in
the vault's `CLAUDE.md` (e.g. "Acme work: projects, clients, internal tools").

## Ignoring a domain

Every domain is used everywhere by default. To leave one out, say so:
- **For a session:** "ignore personal".
- **For a project:** add `kb: ignore personal` to that project's `CLAUDE.md`.

## New machine

Install Obsidian, sign in to Sync and let it bring your vaults into
`~/Documents/knowhow`. Then run `jarvis setup kb <name>` for each vault (or
`kb/bin/setup-kb.sh <name>` from a checkout). It puts back the router symlink and the pointer in `~/.claude/CLAUDE.md`;
it changes nothing else. The skills (`kb-ingest`, `kb-ask`, `kb-lint`,
`kb-import`) come with the Jarvis plugin for Claude Code, not with each vault.

## Handoffs

[handoff](https://github.com/mpzarde/handoff) passes work between machines and
coding agents as short notes. Keep its store in a vault
(`handoff init --kb <vault>`) and each finished note is filed into that
vault's `raw/handoffs/`; ingest keeps a page per project in `wiki/projects/`,
and you can ask "what's the state of <project>?" from `~/Documents/knowhow`.
Live notes in `<vault>/handoffs/` travel with the vault through Obsidian Sync.

## Good to know
- **Skills come from the Jarvis plugin**, so they work from any folder: just
  ask in plain words ("ingest the inbox", "where did I put my lease?"), or
  call them as `/jarvis:kb-ingest` and so on. Vaults set up before the plugin
  have old copies in `.claude/skills/`; `setup-kb.sh` points them out, and
  they can be removed.
- **Re-running is safe.** The script never overwrites a file.
- **Template edits don't reach existing vaults.** Each vault's files are its
  own after setup; edit them there. Re-running `setup-kb.sh <name>` adds
  files a vault is missing (like a new template) but never changes existing ones.
  The router is the exception: it's a symlink, so pulling jarvis updates it.
  If the whole kb folder is one Obsidian Sync vault, Sync brings the router to
  other machines as a plain copy (it doesn't keep symlinks). A current copy is
  fine; `jarvis setup doctor --fix` (or `configure` with `fix: true`) updates an
  old one in place, keeping a backup beside it.
- **History** is Obsidian Sync's per-file version history.
- `KB_USER` sets the name Claude uses for you (default: first word of
  `git config user.name`). `KB_ROOT` moves the kb (default `~/Documents/knowhow`).
- The kb must not be in an iCloud-synced folder (it fights Obsidian Sync).
  The script refuses `~/Documents` if macOS "Desktop & Documents" sync is on;
  turn that off or set `KB_ROOT` elsewhere.
- **Vaults from knowhow's old git mode** keep working; the agent just stops
  committing. Remove their `.git` once Sync carries them.

## Layout
- `bin/setup-kb.sh`: the setup script (`--help` for options).
- `bin/kb-import.sh`: scans an existing vault and copies chosen folders into a kb vault.
- `templates/root/CLAUDE.md`: the router.
- `templates/vault/`: files for a new vault. `dot-` becomes `.` in paths;
  `{{VAR}}` is filled in.
- `templates/global.md`: the pointer added to `~/.claude/CLAUDE.md`.
- `design.md`: decisions and open questions.

## License
MIT. See `LICENSE`.
