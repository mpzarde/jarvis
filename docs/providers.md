# Categories and providers

Jarvis reaches the outside world through **categories**. A category is a
contract: a fixed set of operations. A **provider** is one configured instance
of a provider type, named `<category>.<name>` (e.g. `publish.blog`). A
category can have any number of instances, including several of one type.

Jarvis adds only what Claude's connectors and the iCloud MCP Bridge don't
cover, so there is one category.

## Categories
| Category | Operations | Tool | Types |
|---|---|---|---|
| `publish` | publish (post or draft), check, discover | `publish` (listed by `settings`) | `writeas` |

## Provider types
| Type | Serves | How | Setup |
|---|---|---|---|
| `writeas` | publish | write.as / WriteFreely API with an access token; posts to a blog (collection) or saves an unlisted draft in the account; pictures on this computer go to Snap.as (write.as only) | `--preset write.as` or `writefreely`; `collection` (the blog's alias); `blog_url` for a custom domain; token from `jarvis setup login` |

```toml
[publish.blog]
type = "writeas"
site = "https://write.as"
collection = "myblog"
token = "keychain:jarvis/publish.blog.token"
```

### Pictures
A post can show pictures on this computer by full path
(`![alt](/full/path.jpg)`, or `<img src="...">`). `publish` checks that all of
them are readable, uploads a copy of each (JPEG or PNG, at most 2560 px, no
metadata), puts the links in the post, then posts. If one fails, nothing is
posted. Uploads are logged in `uploads.jsonl` in the state folder, so a retry
reuses them. Images in code are left alone; reference-style images
(`![alt][ref]`) aren't uploaded.

For `writeas` they go to [Snap.as](https://developers.snap.as/docs/api/), part of
Write.as Pro, with the blog's own token. Deleting one is done on Snap.as.

## Accounts
`[accounts.<name>]` holds options shared by several instances (e.g. one
WriteFreely login for two blogs); an instance names it with `account = "..."`.
Setup writes options inline, so it's optional.

## Retired categories
`mail`, `calendar`, `todo`, `notes`, `messenger`, `notify` and `store`, with
the `imap`, `todofile`, `command`, `ntfy`, `discord` and `folder` types, came
from the older server. They're in the git history (before 0.2). Their config
sections are ignored and listed by `jarvis setup status`.

How to add a type or category: [extending.md](extending.md).
