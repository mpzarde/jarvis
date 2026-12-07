# Morning brief

Every weekday morning an agent reads your mail, calendars, to-dos and open
work, cleans up the inbox, and sends you a plan for the day. Set it up by asking
your agent "help me set up my morning brief" (the `morning` skill).

## What it does
1. **Triage mail** across Gmail, iCloud and later Outlook.
   - Junk goes to the provider's junk folder.
   - Unimportant mail gets archived.
   - Important mail is summarized and enhanced: who it is from, what they want,
     by when, and a suggested next step.
2. **Today's must-dos**, taken from calendar events, deadlines in mail and to-dos.
3. **Delegate to agents:** two or three items an agent could take this morning,
   each with a ready-to-paste prompt for whichever agent you use.
4. **Deliver the digest** by email and/or Discord, and file a copy in the store
   (a local folder) so the next run can see what was planned and what
   is still open.

## Setting it up
Ask your agent "help me set up my morning brief". The `morning` skill interviews
you and saves two things:
- **Settings** in `[workflow.morning]`: which sources feed it (categories such
  as `mail`, or instances such as `mail.work`), the time window, and the delivery.
  ```toml
  [workflow.morning]
  sources = ["mail", "calendar", "todo"]
  since = "24h"
  until = "today"
  deliver = "morning"

  [deliver.morning]
  to = ["mail.personal:me"]
  file = ["store.local"]
  ```
- **Preferences** in the store under `morning/preferences`, in your own words:
  who is always important, what is noise, what must never be missed, archive and
  junk rules, and what you're happy to delegate.

Each run calls `gather(workflow="morning")`, which returns the items plus those
settings, your preferences and yesterday's brief.

## Safety
- "Delete" = archive. "Spam" = move to the provider's junk folder. Never hard-delete.
- Suggest mode (the default): no mail is moved. The digest lists what it *would*
  have archived or junked so you can check its judgment. Switch with
  `jarvis setup mode act` once it is trustworthy.
- Every message it moves gets a `jarvis` label or flag, and every action is logged
  to `~/.local/share/jarvis/actions.jsonl`, so it can be found and undone.

## Folder mapping
| Provider | Archive | Junk |
|---|---|---|
| Gmail | `[Gmail]/All Mail` (removes the Inbox label) | `[Gmail]/Spam` |
| iCloud | `Archive` | `Junk` |
| Fastmail | `Archive` | `Spam` |
| Outlook (planned) | `Archive` | `Junk Email` |

IMAP folders are found automatically by `jarvis setup discover`.

## Sources
See [providers.md](providers.md).
- **mail:** any IMAP account (Gmail, iCloud, Fastmail, ...). Outlook through
  Microsoft Graph is planned. Calendar invites in mail count as events.
- **calendar:** CalDAV (iCloud and others) and Outlook through Graph or a
  published ICS link are planned.
- **todo:** any JSON-printing tool through `command` today; text files, Todoist
  and Apple Reminders (macOS only) are planned.
- **notes, messenger:** planned.

## Running it every morning
Planned: `jarvis setup schedule morning` will install a launchd (macOS) or
systemd (Linux) timer that runs the brief with your agent of choice, for example
Claude Code on your Claude plan or pi against a local model. Until then, ask your agent to "run my morning brief".

## Roadmap
1. Tune the morning skill in suggest mode, against a cloud model and a small local model.
2. `caldav` calendars, to-do providers (`folder` text files, `todoist`,
   `eventkit`), `discord` messenger.
3. Scheduled runs, then act mode.
4. Outlook (Microsoft Graph).
5. HTTP transport so agents on other machines can use one Jarvis server.
