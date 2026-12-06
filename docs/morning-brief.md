# Morning brief

Every weekday morning an agent reads Martin's mail, calendars, to-dos and open
handoffs, cleans up the inbox, and emails him a plan for the day.

## What it does
1. **Triage mail** across Gmail, iCloud and later Outlook.
   - Junk goes to the provider's junk folder.
   - Unimportant mail gets archived.
   - Important mail is summarized and enhanced: who it is from, what they want,
     by when, and a suggested next step.
2. **Today's must-dos**, taken from calendar events, deadlines in mail, to-dos and
   open handoff notes.
3. **Delegate to agents:** two or three items an agent could take this morning,
   each with a ready-to-paste prompt for herdr. Track how many are delegated per day.
4. **Deliver the digest** by email and/or Discord, and file a copy in the store
   (local folder, later knowhow) so the next run can see what was planned and what
   is still open.

## Safety
- "Delete" = archive. "Spam" = move to the provider's junk folder. Never hard-delete.
- `MORNING_MODE=suggest` (the default for the first one or two weeks): no mail is
  moved. The digest lists what it *would* have archived or junked so Martin can
  check its judgment. Switch to `act` once it is trustworthy.
- Every message it moves gets a `jarvis` label or flag, so its actions can be found
  and undone.

## Folder mapping
| Provider | Archive | Junk |
|---|---|---|
| Gmail | remove from Inbox (All Mail) | `[Gmail]/Spam` |
| iCloud | `Archive` | `Junk` |
| Outlook | `Archive` | `Junk Email` |

## Sources and outputs
Read through the Jarvis MCP server's tools, by category. See [providers.md](providers.md).
- **mail:** Gmail and iCloud (IMAP), Outlook later (Graph). Invites count as events.
- **calendar:** iCloud (CalDAV). Outlook (work) through Graph or an ICS link, depending on work policy.
- **todo:** text files in a folder, Todoist, Apple Reminders (Mac only), handoff notes.
  Any mix can be on at once.
- **notes, messenger:** optional inputs, later.
- **Output:** The `deliver` tool sends to mail and/or Discord and files the
  brief in the store, which the next run reads first.
- Everything runs on macOS and Linux. Mac-only sources are optional.

## Build order
1. The Jarvis MCP server core (config, accounts, category contracts, the
   `gather`, `read`, `act`, `store`, `deliver` tools, admin CLI), the `imap` provider for Gmail and iCloud, and the `folder` store.
2. The `morning` skill in suggest mode.
3. Run it by hand in pi against Splash and tune the skill until the digest is useful.
4. `caldav` (iCloud calendars), `command` (handoffs, knowhow), `discord` (messenger).
5. launchd schedule on the Mac mini, then switch to `act`.
6. Outlook (work) calendar and mail through `graph`, or `ics` for the calendar.
7. HTTP transport so agents on other machines can reach the server on the Mac mini.

## Open questions
- Does the work tenant allow user consent for a Graph app (Calendars.Read)? Is
  calendar publishing (ICS) allowed?
- Where is the to-do folder, and is Todoist being restored?
- Python for the tools? (assumed)
- Digest address, and are Gmail/iCloud app passwords set up?
