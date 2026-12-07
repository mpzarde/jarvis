# Categories and providers

Jarvis connects to the outside world through **categories**. A category is a
contract: a fixed set of operations and a fixed item shape. A **provider** is one
implementation of a category, set up in the config file. Each category can have
any number of providers, and Jarvis queries all of them.

Adding a source should mean adding a config entry. The skills reason about
categories, never about providers.

## Categories
| Category | Direction | Operations | Item | Providers (planned) |
|---|---|---|---|---|
| `mail` | in, out | list, read, archive, junk, send, reply (draft) | message | Gmail and iCloud (`imap`), Outlook (`graph`) |
| `calendar` | in | list, read | event | iCloud (`caldav`), Outlook (`graph` or `ics`) |
| `todo` | in, write | list, read, add, complete | task | JSON or Markdown file (`todofile`), Todoist (`todoist`), Apple Reminders (`eventkit`, Mac only), any tool via `command` |
| `notes` | in | list, read, search | note | TBD (Apple Notes, Obsidian folder, ...) |
| `messenger` | in, out | list, read, send | message | Discord (`discord`, a bot) |
| `notify` | out | send | – | Push notifications (`ntfy`) |
| `store` | write, read | put, get, search | entry | local Markdown folder (`folder`); other stores later |

- **In** categories feed the brief. Their items come back from `gather`.
- **Out** categories deliver results (a provider may also be read-only). `send` only reaches destinations named in the
  config. The model never chooses a recipient.
- **store** is Jarvis's memory: each brief, what was planned and what was
  delegated, so the next run can see what's still open.

## Accounts and providers
One login often serves several categories. A work Microsoft account, for example,
covers mail, calendar and maybe To Do. So credentials live in **accounts**, and
providers point at an account.

```toml
mode = "suggest"                 # suggest | act
timezone = "America/Toronto"

# --- Accounts: how to log in, defined once ---
[accounts.gmail]
user = "you@gmail.com"
password = "keychain:jarvis/gmail"

[accounts.icloud]
user = "you@icloud.com"
password = "keychain:jarvis/icloud"          # app-specific password

[accounts.work]
type = "microsoft"
tenant = "organizations"
client_id = "<app registration id>"
token = "keychain:jarvis/work"               # cached OAuth token

[accounts.discord]
token = "keychain:jarvis/discord-bot"

# --- Providers, grouped by category ---
[mail.gmail]
type = "imap"
account = "gmail"
host = "imap.gmail.com"
destinations = { me = "you@gmail.com" }
archive = "[Gmail]/All Mail"                 # moving here removes the Inbox label
junk = "[Gmail]/Spam"

[mail.icloud]
type = "imap"
account = "icloud"
host = "imap.mail.me.com"
archive = "Archive"
junk = "Junk"

[calendar.icloud]
type = "caldav"
account = "icloud"
url = "https://caldav.icloud.com"
calendars = ["*"]

[calendar.work]
type = "graph"                               # or: type = "ics", url = "keychain:jarvis/work-ics"
account = "work"
enabled = false                              # until the tenant allows the app

[todo.files]
type = "folder"
path = "~/Notes/todo"                        # *.md and *.txt, searched recursively

[todo.todoist]
type = "todoist"
token = "keychain:jarvis/todoist"
enabled = false

[todo.reminders]
type = "eventkit"                            # macOS only; skipped elsewhere
lists = ["*"]
enabled = false

[messenger.discord]
type = "discord"
account = "discord"
destinations = { me = "dm:<your user id>" }

[store.local]
type = "folder"
path = "~/.local/share/jarvis/store"

# --- Where results go ---
[deliver.morning]
to = ["mail.gmail:me", "messenger.discord:me"]   # named destinations only
file = ["store.local"]
```

Nobody edits this file by hand: `jarvis setup` writes it from each type's setup
contract (fields, presets, discovery), driven by an agent with the `jarvis` skill.
See [setup.md](setup.md). `[accounts]` is optional:
setup writes logins inline per instance.

Config lives in `~/.config/jarvis/config.toml`, outside the repo. The repo has
`config.example.toml`. Secrets are `keychain:` references resolved through
`keyring`: the Keychain on macOS, the Secret Service on Linux.

## Interface: the Jarvis MCP server
The Jarvis program is an **MCP server**. Any agent that speaks MCP (pi, Claude
Code, Codex, Claude Desktop, ...) connects to it and gets the same few coarse
tools. It doesn't get one tool per provider:

| Tool | Does |
|---|---|
| `providers` | List the providers in each category and whether each one is reachable |
| `gather(since, until, categories, workflow)` | Query every enabled input provider and return one normalized list; with `workflow`, also its settings, preferences (its own and shared per category, e.g. `mail/preferences`), last result, other workflows' latest results, and the scheduled run in progress |
| `read(provider, id)` | Full detail for one item |
| `act(provider, action, ids)` | `archive`, `junk`, `complete`. Refuses unless `mode = "act"` |
| `store_get / store_search / store_put` | Read and write Jarvis's memory |
| `draft_reply(provider, id, body, send)` | Reply to a message's sender: a draft in the mailbox, or sent if `send`, act mode, the provider's `replies = "send_known"`, an attended session and a known correspondent all allow it |
| `add_todo(title, due, notes, source)` | Add a to-do to the first list that can take one; never duplicates; not gated by mode (it only adds) |
| `deliver(name, subject, body)` | Send a result to the destinations set in `[deliver.<name>]`, and file it in the store |

- **Safety lives in the server, not in the prompt.** Suggest mode, never deleting,
  and named destinations only are enforced by these tools whichever agent calls them.
- **Skills as MCP prompts.** The server also offers each bundled skill
  as an MCP prompt (`morning`, ...). That way an MCP client that never reads the
  repo still gets the judgment along with the tools.
- **Transports.**
  - stdio, for an agent on the same machine.
  - Streamable HTTP (planned), served from one machine for agents on others. This
    is also how agents off a Mac could get Apple Reminders: the `eventkit`
    provider runs inside the server on the Mac. HTTP requires a bearer token (from the
    keyring) and listens only on the LAN or Tailscale, never the open internet.
- **pi** uses MCP through its built-in support (pi 0.99+) or `pi-mcp-adapter`.
  The adapter hides servers behind a single proxy tool. Check that small local
  models still call Jarvis tools reliably that way; prefer exposing them directly.
- **CLI.** `jarvis setup` and `jarvis connect` (see [setup.md](setup.md)),
  `jarvis serve`, `jarvis providers` (health check), and
  `jarvis call <tool> key=value ...` for running a tool without an agent.

Providers are addressed as `category.name`, for example `mail.gmail`.
`gather` doesn't fail when one provider fails: it returns everything else plus an
`errors` list.

## Normalized item
```json
{
  "category": "mail",
  "provider": "mail.gmail",
  "id": "provider-local id",
  "title": "subject / event title / task title",
  "from": "sender or organizer, if any",
  "date": "ISO time a message arrived",
  "start": "ISO time, events only",
  "end": "ISO time, events only",
  "due": "ISO time, tasks",
  "snippet": "short text",
  "url": "deep link, if any",
  "actions": ["archive", "junk"],
  "meta": { "invite": true, "delegable": true }
}
```
Mail and messenger providers turn calendar invites (`text/calendar` parts) into
`meta.invite`, so a meeting that arrives as a message counts as an event.

## Provider types
Core types speak web protocols, so Jarvis runs the same on macOS and Linux.

| Type | Serves | How | Platform |
|---|---|---|---|
| `imap` | mail | IMAP + SMTP, app password; replies drafted with IMAP APPEND | any |
| `caldav` | calendar (todo where the server allows) | CalDAV | any |
| `ics` | calendar | Fetch a published `.ics` URL, read-only | any |
| `graph` | mail, calendar, todo | Microsoft Graph, OAuth device-code login | any |
| `todofile` | todo | A JSON list or Markdown checkboxes in one file; add, complete | any |
| `todoist` | todo | Todoist REST API, API token | any |
| `discord` | messenger | Discord bot API: reads chosen channels, posts to named ones, never pings | any |
| `ntfy` | notify | ntfy publish API (ntfy.sh or self-hosted); the topic is a secret | any |
| `folder` | store, notes, todo | Markdown or text files in a folder | any |
| `command` | any category | Runs a command that speaks the category's JSON | any |
| `eventkit` | calendar, todo | EventKit through pyobjc | macOS only, optional |

`command` is the escape hatch. Any script that speaks a category's JSON becomes a
provider without changes to Jarvis.

How to add a type, a category or a command provider: [extending.md](extending.md).
Built so far: `imap`, `todofile`, `ntfy`, `discord`, `folder` (store), `command`.

## Open decisions
### Outlook and work accounts
Work accounts often can't be added to a desktop calendar app, so Outlook goes
through the web. In order of preference:
1. `graph` with OAuth device-code login. This needs the work tenant to let users
   consent to an app with `Calendars.Read`. Many tenants require admin approval.
2. `ics`, if Outlook on the web allows publishing the calendar. Read-only, may be
   disabled by policy.
3. Forward work invites to a personal mailbox. They then arrive with `meta.invite`.

Scraping Outlook on the web with a headless browser is not planned: it's fragile
and likely against work IT policy.

### To-dos
Any mix of these can be on at once. `gather` returns them all, and the skill
merges duplicates (the same task in two places) when it builds the brief.
- **A to-do file (`todofile`, built):** works everywhere, and the files can be edited by hand,
  synced, or kept in git. One task per line, Markdown checkboxes:
  ```
  - [ ] Book dentist due:2026-12-09
  - [ ] Renew passport due:2027-01-15 !high
  - [x] Pay hydro
  ```
  `due:YYYY-MM-DD` and `!high` are optional. The Obsidian Tasks date (`📅 2026-12-09`)
  is also read. Lines without a checkbox are ignored. `complete` ticks the box in
  place; it never deletes a line.
- **Todoist (`todoist`):** REST API with an API token. Works on any platform.
- **Apple Reminders (`eventkit`):** Mac only. On any other platform the provider is
  skipped with a note in `errors`, not a failure. This is the only supported way to
  read them: Reminders left CalDAV with the iOS 13 upgrade.
  Rejected: reading through icloud.com (private CloudKit API through `pyicloud`).
  It needs the main Apple ID password stored on disk and can break without notice.
  Jarvis uses no private APIs.

### Messenger privacy
Discord messages are not end-to-end encrypted. A digest sent there leaves your
machines, the same as one sent by email. Keep the messenger version short, or link
to the stored copy.
