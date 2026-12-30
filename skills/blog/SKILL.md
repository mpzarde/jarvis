---
name: blog
description: Help the user write a blog post and publish it - to write.as through Jarvis's publish tool, or to zardecki.dev by handing the finished post to the zardeckidev repo. Use when the user wants to write, edit or publish a blog post or article.
---

# Blog

Two places a post can go:
- **write.as** (personal blog): Jarvis's `publish` tool posts it. Destinations
  are the `blogs` in Jarvis's `settings` (e.g. `publish.blog`); nothing else
  can be reached.
- **zardecki.dev** (the studio site, posts about the apps and how they were
  built): a handoff. That repo (`~/projects/zardeckidev`) owns how a post is
  added: its `AGENTS.md`, "Adding a blog post".

Ask which one if it isn't obvious from the topic.

## Write
1. Ask what the post is about, who it's for, and the one thing a reader
   should take away. Ask for notes, links or a draft if the user has them; the
   vaults may hold background (`ask` the knowledge base).
2. Propose a title and a short outline. Wait for a yes.
3. Draft in the user's voice: first person, plain, concrete, short
   paragraphs, no filler intro or summary ending. Their past posts are the
   reference for tone (write.as: read the blog; zardecki.dev: `blog/*.html`).
4. Revise until the user says it's done. Mark anything you're unsure is true
   with `[check]` and list those at the end; never publish with one left.

Keep the working draft in the personal vault (`kb.vault.path` from Jarvis's
`settings` tool) as `projects/blog/<slug>.md` if the user wants it kept
between sessions (ask the first time).

## Pictures (write.as)
Put pictures in the draft by their full path on this computer:
`![A short description](/full/path/photo.jpg)`. `publish` uploads each one to
Snap.as (part of Write.as Pro) and puts its link in the post, so the user never
uploads by hand.
- Use files the user gives you, or find them in Photos through the iCloud MCP
  Bridge: `photos_search` (`preview: true`), then `photos_export`, which
  saves to `~/Library/Mobile Documents/com~apple~CloudDocs/Photos Export/`. If
  there's no `photos_export` tool, ask the user to export the picture from Photos,
  or to turn on **Allow export** for Photos in the bridge app ("Allow changes"
  isn't needed).
- Look at each picture and write its description (the alt text) from what it shows.
- HEIC, JPEG, PNG and WebP work, animated GIFs don't. The copy that's uploaded has
  no metadata (no location or camera); the file itself isn't changed.
- Pictures already online stay as links. A WriteFreely blog takes only those.

## Publish to write.as
1. Show the final title and the whole body once more, and list the pictures that
   will be uploaded.
2. Publish only when the user says to publish that text ("publish it", "post
   it"). "Looks good" isn't a yes to publish; ask.
3. Call `publish` with the destination, title and body (Markdown, without the
   title). `draft: true` when the user wants to look at it on write.as first;
   it lands in their drafts, unlisted, and they move it to the blog there.
   Pictures are uploaded for a draft too, and anyone with their link can see them.
   If a picture fails, nothing is posted. Fix it and call again with the same
   text: pictures already up aren't uploaded twice.
4. Give the user the link. Jarvis can't edit or delete a post: changes after
   publishing are made on write.as.

The blogs are in `settings` (`blogs`). If there's none, or it isn't logged
in, run the `configure` skill; if the `publish` tool is missing, the `jarvis`
skill. Never ask for the write.as password or
token: the user runs `jarvis setup login <destination>` in a terminal.

## Hand off to zardecki.dev
When the post is final:
1. Give the user the post as clean Markdown: title, a one-sentence
   description (for the card on `blog.html` and the meta tags), a slug in
   kebab-case, and the body.
2. Save it to `~/projects/zardeckidev/drafts/<slug>.md` only if the user asks.
3. Give them this prompt to run in a Claude Code session in
   `~/projects/zardeckidev`:

   > Add the blog post in `drafts/<slug>.md` (or pasted below) as described in
   > AGENTS.md, "Adding a blog post". Show me the page before committing.

Don't edit that repo's pages, commit or push from here: that session does it.
