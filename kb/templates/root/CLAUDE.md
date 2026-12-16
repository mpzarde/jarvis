# Knowledge base root

Each subfolder here with its own `CLAUDE.md` is a vault for one domain; the
folder name is the domain. Inside a vault, its `CLAUDE.md` governs. Vaults
reach other devices by Obsidian Sync; there's no git. Find vaults by listing;
don't assume names.

## Domains
Use every vault by default. Skip a domain only when the user says to ignore
it, in the session or in the current project's `CLAUDE.md`
(e.g. `kb: ignore personal`).

## Ask
- Read each vault's `index.md`, then follow topic indexes in the relevant ones.
- If the indexes don't answer it, search every vault's `wiki/` and `raw/`
  (page text and file names) before saying it isn't there.
- For "where did I put X" questions, give the vault and file path.
- For the state of a project, read the project note in `projects/`, its page
  in `wiki/projects/` and the open handoff notes in `handoffs/`, in each vault
  that has them.
- Cite pages with the vault prefix (`personal/wiki/...`). Say when an answer
  draws on more than one vault.
- To file an answer back, pick one vault and follow its rules.

## Ingest from `inbox/`
- The user drops files in `inbox/`. For each file, read it and pick the vault
  whose domain fits (folder name, `index.md`, existing pages).
- If one vault clearly fits, move the file into its `raw/`, then ingest it
  with the `kb-ingest` skill (Jarvis plugin), under that vault's rules.
- Handoff notes (`handoff-<id>.md`, with `repo:` and `branch:` in their
  frontmatter) go to `raw/handoffs/<repo>/<id>.md` in the vault, so ingest
  treats them as project notes.
- If none fits, ask whether to create a vault (`jarvis setup kb <name>`, or `setup-kb.sh <name>` next to
  `kb-import.sh` below). If more than one fits, or you're unsure, ask.

## Import an existing vault
When the user asks to import or convert a notes vault or folder, it's copied,
never moved or changed. Anything inside this kb folder can't be imported.
- The tool is `kb/bin/kb-import.sh` in the jarvis repo, found through this
  file's symlink: `"$(dirname "$(readlink CLAUDE.md)")/../../bin/kb-import.sh"`.
- Scan it: `kb-import.sh scan <path>`. `(root)` is the files at its top only;
  subfolders are separate entries.
- Ask which entries to include and which vault each goes to (suggest one from
  a few sample notes). If none fits, offer `jarvis setup kb <name>`.
- For each vault, follow the `kb-import` skill (Jarvis plugin) from step 3.

## Never
- Link or copy one vault's pages into another vault.
- Edit, move or ingest anything in a vault's `handoffs/`: the handoff
  tool manages it, and files finished notes into `raw/handoffs/` itself.
