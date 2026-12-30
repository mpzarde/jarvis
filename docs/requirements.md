# Requirements

What I want from my personal system, where each piece runs, and what's missing.
This drives the roadmap. Status: built as planned in 0.2 (2026-12-15), apart
from the Duet trial and the open questions below.

## Model in one paragraph
**Duet** reminds me, sends the morning brief and updates, and does light work
through its connectors (Gmail, the iCloud MCP Bridge), remembering my
preferences in Claude memory. **Claude Code at a desktop** does the real work:
writing and publishing, the knowledge base, journal help, project reviews,
documents. **Jarvis** is the skills, knowledge-base tooling and one small local
tool that Claude Code uses for that work. The iPhone is for reading, Duet and
Obsidian, not for publishing.

## Assumptions
- **Claude first.** pi, with a local model, is also supported through
  `jarvis connect pi` (decided 2026-12-15).
- **Duet** has Gmail and the bridge connected, and uses and adds to my Claude
  memory. Its messages are the output: no delivery or notify providers.
- **No unattended Claude Code runs and no remote Jarvis server**, unless
  something below proves it necessary.
- **The iCloud MCP Bridge** (`icloud-mcp-bridge`, folder `~/projects/master-mcp`)
  serves calendars, Reminders, iCloud Drive, Photos and iCloud Mail, to Duet
  and to Claude Code alike. It stays an iCloud bridge and nothing else.
- **Gmail and Google Calendar** come through Claude's own connectors.
- **Obsidian with Obsidian Sync** for notes, the journal and the knowledge
  base, on every device. No git for vaults.
- **Apple Reminders** for to-dos and project next actions.
- **Everything is changed by talking**, to Duet or Claude. Never config by hand.

## Machines
| Machine | Role |
|---|---|
| **Gateway** (always-on Mac) | iCloud MCP Bridge; local model. Nothing new for Jarvis |
| **Desktops** (devbox, plus Windows and Linux) | Claude Code with Jarvis skills; Obsidian with the vaults |
| **iPhone** | Duet, the Claude app, Obsidian |

Specific hosts are in `AGENTS.local.md` (not committed).

## Workflows

### 1. Morning brief (Duet)
- **When:** 07:00 by default; changed by telling Duet.
- **Shows:** today's calendar events; Reminders due today or overdue; mail that
  needs me today; the next action of my focus project (see 5).
- **How:** Duet's own brief, from the bridge and Gmail. Project focus comes
  from the per-project Reminders lists; what "needs me today" means comes from
  what I've told Duet (Claude memory).
- **Needs from Jarvis:** nothing. What to tell Duet is in
  [workflows.md](workflows.md); the focus is the one high-priority reminder
  in the project lists.

### 2. Break reminders
- During the working day, e.g. every 90 minutes: a recurring Reminder or Focus
  schedule, or Duet. No Claude Code.

### 3. Journal (Obsidian, Claude Code)
- **Proposal:** daily notes in the `personal` vault (`journal/YYYY-MM-DD.md`),
  one template with a few prompts (what happened, what I worked on, how I
  feel, one thing for tomorrow). Written in Obsidian on any device.
- **Nudge:** an evening message from Duet.
- **Claude Code:** helps write the entry when asked, from the day's calendar
  and Reminders; a weekly look back; lasting things (decisions, people, ideas)
  go into the knowledge base.
- **Rule:** the journal is mine. Claude drafts or appends only when asked and
  never rewrites past entries.
- **Built:** the `journal` skill and `templates/journal.md` in each vault.

### 4. Blogging (Claude Code)
- **write.as (blogging platform): published by Jarvis.** The `blog` skill
  helps write the post; when I say publish, Jarvis's `publish` tool posts it
  through the write.as API. The token stays in the keyring and never enters a
  chat. `publish` only reaches named destinations in the config, so another
  platform can be added the same way later.
- **Pictures in a write.as post: uploaded by `publish`** to Snap.as, without
  metadata, with the links put in the post (added 2026-12-30, after doing it by
  hand for the first post).
- **500px: a handoff.** It closed its open API in 2018. The `500px` skill finds
  and exports the photo and writes the title, description and tags; I upload it.
- **zardecki.dev (static site, files plus git push to GitHub Pages): a
  handoff.** Too particular to build into Jarvis. The `blog` skill gives the
  finished post plus a prompt to run in `~/projects/zardeckidev`, which owns
  how a post is added (page template, link in `blog.html`, commit, push).
- **Built:** the `blog` skill; `publish` with a `writeas` provider and
  `jarvis setup login` for the token; "Adding a blog post" in
  `zardeckidev/AGENTS.md`.

### 5. Projects and priorities (Claude Code, seen by Duet)
- **Projects now:** writing fiction; Big Red Country (game, `~/projects/brc`);
  solutions for simpler digital living.
- **Each project has:** a goal, why it matters, what done looks like, an
  optional deadline, milestones, a progress log, and next actions.
- **Where:** a project note in the vault (`projects/<name>.md`) for the
  definition and progress; a Reminders list per project for next actions, so
  Duet sees them through the bridge.
- **Prioritizing through questions:**
  - *New project:* Claude asks the questions above and writes the note.
  - *Weekly review:* what moved, what's blocked, energy and interest, any
    deadlines; then Claude proposes this week's focus and the next action per
    project, and updates the Reminders lists.
  - *Daily:* Duet's brief shows the focus project's next action.
- **Built:** the `projects` skill (intake, weekly review, ranking, focus) and
  `templates/project.md`. The focus shows in Reminders as the one
  high-priority next action, which Duet's brief picks up.

### 6. Mail tidy (Duet)
- **Rule:** mail matching my rules is moved without asking: junk to spam, the
  rest to the archive. Everything else is left alone. Never deleted.
- **Rules are trained as I go.** I tell Duet "filter out mail like this" (or
  "this wasn't junk") about a message, with a reason if it helps.
- **Where rules live, in order of preference:**
  1. Claude memory, which Duet uses and adds to. Nothing to build.
  2. If memory proves too fuzzy for an exact list: one file,
     `Jarvis/mail-rules.md` in iCloud Drive, that Duet reads and updates
     through the bridge (`drive_read`, `drive_write`). "Check my email and
     sort it by mail-rules.md." Each rule: match, action, reason, date added,
     example. Still nothing to build.
  3. Only if both fail: a coarse memory tool in Jarvis, which would mean a
     remote Jarvis server.
- **Digest:** once a week Duet summarizes what it moved and why, so I can
  correct it; each correction becomes a rule.
- **Moves:** Gmail connector and the bridge (`mail_move`).
- **To verify:** that Duet archives and junks on its own without asking each
  time.

### 7. Personal knowledge (knowhow, Claude Code)
- **Save:** drop a source in the inbox; Claude ingests it into the right
  vault, writes and links pages, cites sources.
- **Ask:** "what do I know about X" across all vaults. From the phone:
  Obsidian search.
- **Built:** knowhow folded in as `kb/`; its skills ship in the plugin.

### 8. Documents (Claude Code)
- **What:** original files to keep and find again: tax, home, car, health,
  contracts, receipts, manuals, warranties.
- **Not the same as knowhow:** documents are kept as they are; knowhow holds
  what I learned from them.
- **Proposal:** one tree in iCloud Drive (`Records/<area>/YYYY-MM-DD <what>.pdf`),
  an inbox Claude files from with consistent names, and a knowhow page only
  when a document carries knowledge (warranty terms, a policy number, a
  renewal date). Renewal dates go into Reminders, so Duet's brief shows them.
- **Built:** the `documents` skill. Filing needs a Mac or Windows session (local
  iCloud Drive) until the bridge has write tools.

### 9. Every platform
- Duet and the Claude app on the iPhone and the web; Claude Code on Mac,
  Windows and Linux; vaults on all of them through Obsidian Sync.
- The gateway runs the bridge. If it drops offline, iCloud data goes dark for
  Duet and Claude Code.
- **Built:** Duet's brief checks `bridge_status` first and says when iCloud
  data is missing. An alert that doesn't wait for the brief belongs in the
  bridge's repo.

## Vaults
knowhow is the toolkit, not a vault. Vaults hold domains.
- **Split only where the rules differ:** who may see it, which rules apply.
  Links don't work across Obsidian vaults, so every extra vault costs
  something.
- **`personal`** (exists): the wiki Claude maintains (`raw/`, `wiki/`), plus
  folders that I write and Claude only reads unless asked:
  - `journal/`: daily notes. Lasting things get ingested into the wiki like any
    other source.
  - `projects/`: one note per project, linked to the wiki.
- **Work** (Egistix): its own vault if ever needed, never mixed with personal.
- **A separate journal vault** only if the journal ever needs different
  privacy from the rest of `personal`.
- **Sync:** Obsidian Sync only. knowhow's git mode goes away when it's folded
  in; history comes from Obsidian Sync's version history.
- Vault rules know `journal/`, `projects/` and `templates/` (not ingested in
  place, not linted as wiki).

## Jarvis after the change
- **Skills:** journal, blog, projects, documents, kb (from knowhow), weekly
  review. Shipped as a Claude Code plugin.
- **Server:** the existing local (stdio) MCP server, trimmed to the `publish`
  tool. It keeps what's already built: keyring secrets, named destinations,
  setup by contract, safety rules in the server.
- **CLI helpers:** kb setup and import (from knowhow).
- **Goes away:** `imap` providers, `gather`, `act`, `draft_reply`, `deliver`,
  `notify`, `discord`, the `morning` and `mail-check` skills (Duet does
  both), scheduled runs, multi-agent setup. Kept in git history, not deleted
  from it.

## Repo consolidation
One project to look after for everything that isn't iCloud:
- **Fold knowhow into jarvis.** Its setup script, templates and vault skills
  move here (e.g. `kb/`), without the git mode. Vaults stay where they are;
  this repo holds tools and rules, never content.
- **The iCloud MCP Bridge stays separate.** A signed Swift Mac app with its own
  build and release cycle, iCloud only.
- **Update AGENTS.md principles** to match: Claude ecosystem; Duet for
  reminders and light work; Claude Code at a desktop for real work; skills
  first, one small local tool.

## Also wanted (candidates)
- **Weekly review** (Friday or Sunday): projects, Duet's mail digest, journal
  look back. A Duet reminder, done in Claude Code.
- **End-of-day shutdown:** tomorrow's preview and what's still open (Duet).
- **Follow-ups:** mail I sent with no reply (Duet already does this).
- **Renewals and deadlines:** domains, certificates, Apple developer program,
  passport, bills, as Reminders.
- **Quick capture from the iPhone:** tell Duet or write in Obsidian; sorted
  into Reminders, the journal, a project or knowhow at the next desktop
  session. Memoket voice recordings could feed it.

## Open questions
1. Does Duet archive and junk mail on its own, or ask each time?
2. Does Claude memory keep mail rules exact enough, or do they need
   `mail-rules.md`?

## Plan (proposed order)
1. Try Duet for a week: morning brief with preferences told to it; mail tidy
   with rules in memory.
2. Fold knowhow into this repo (without git mode); update AGENTS.md, the
   roadmap and the README.
3. Projects: template, `projects` skill, Reminders lists.
4. Blog: `blog` skill; trim the server to `publish` with write.as; "add a post"
   in `zardeckidev`.
5. Journal: template, `journal` skill, evening nudge from Duet.
6. Documents: folder tree, `documents` skill.
7. Weekly review tying together projects, the mail digest and the journal.
