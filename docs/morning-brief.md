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
- **Preferences** in the store, in your own words. Mail rules (who is always
  important, what is noise, what must never be missed, archive and junk rules)
  go under `mail/preferences`, shared with every workflow that reads mail, such
  as the [mail check](#mail-checks). What's particular to the brief (what you're
  happy to delegate, what to include) goes under `morning/preferences`.

Each run calls `gather(workflow="morning")`, which returns the items plus those
settings, both sets of preferences, yesterday's brief and what other workflows
found most recently.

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
- **todo:** a JSON or Markdown file (`todofile`), or any JSON-printing tool
  through `command`. Todoist and Apple Reminders (macOS only) are planned.
- **messenger:** Discord channels through a bot (`discord`).
- **notes:** planned.

The brief can also go out as a push notification (`notify`, e.g. ntfy) or a
Discord message, though a full brief reads better by mail.

## Running it every morning
```sh
jarvis setup schedule morning --at 07:30 --days weekdays --agent pi
```
This saves `schedule = { at = ["07:30"], days = "weekdays" }` and `agent` in
`[workflow.morning]`, and installs a launchd agent (macOS), a systemd user timer
(Linux) or a tagged crontab line. At 07:30 the job runs `jarvis run morning`,
which starts the agent unattended (`pi -p`, `claude -p` or `codex exec`) with a
short prompt naming the skill. A run missed while the machine slept happens on
wake. Runs never overlap. `jarvis setup status` shows the schedule and recent
runs; output goes to `logs/morning.log` in the state folder. You can still just
ask your agent to "run my morning brief".

## Mail checks
The `mail-check` skill sets up a separate, frequent workflow ("check my mail
every 15 minutes", "at 10, 2 and 6"). It uses the same `mail/preferences`,
looks only at mail since the last check (`since = "last"`), tidies it in act
mode, and sends a short notification only when something is important.
```toml
[workflow.mail-check]
sources = ["mail"]
since = "last"
deliver = "mail-check"                 # e.g. to notify.phone:me
schedule = { every = "15m", between = "07:00-22:00" }
agent = "pi"
only_if_new = true                     # no new mail: the agent isn't started
```
The workflows stay separate instead of calling each other: they share the rules
(`mail/preferences`) and each other's latest results through the store. A check
that should behave differently at some times ("at 18:00 send a summary even if
nothing is urgent") says so in `mail-check/preferences`; each run knows its
scheduled time. Differences Jarvis enforces (sources, destination, agent) make a
separate workflow.

## Roadmap
1. Tune the morning skill in suggest mode, against a cloud model and a small local model.
2. `caldav` calendars, more to-do providers (`todoist`, `eventkit`).
3. Act mode, once suggest mode has earned trust.
4. Outlook (Microsoft Graph).
5. HTTP transport so agents on other machines can use one Jarvis server.
