---
name: 500px
description: Get the user's photos ready for 500px and hand them over to upload - find them in Photos or take an exported file, export full quality, and write the title, description and tags. Use when the user wants to post, publish or upload a photo to 500px.
---

# 500px

500px has no open upload API, so this is a handoff: you prepare everything, the
user uploads. Don't use its site's private API or old API, and don't ask for the
500px password.

## 1. Get the photo
- **A file the user names or attaches:** use it. Don't change or move the original.
- **From Photos:** the iCloud MCP Bridge. Find it with `photos_search` (date,
  place, album, favorites, kind; `preview: true` shows a contact sheet), look
  closer with `photos_get`, and let the user pick. It can't search by people,
  title or what's in the picture: narrow by date or place, then look at the
  contact sheets.
- **Export it** with `photos_export`, version `current` (with edits). It saves to
  `Photos Export` in iCloud Drive; on a Mac that's
  `~/Library/Mobile Documents/com~apple~CloudDocs/Photos Export/`. The bridge may
  run on another Mac, so the file can take a minute to arrive.
- **No `photos_export` tool:** tell the user which photo it is (date, place) and
  ask them to export it from Photos (File > Export). To let Claude do it, they turn
  on **Allow export** for Photos in the iCloud MCP Bridge app, on the Mac that runs
  it. "Allow changes" isn't needed: never suggest it for this.

## 2. Check the file
- Hand over a JPEG. On a Mac, convert HEIC to a copy beside it:
  `sips -s format jpeg -s formatOptions 100 in.heic --out out.jpg`.
- Look for a location: `mdls -name kMDItemLatitude <file>`. If there is one, say
  so and ask whether it may stay, above all for photos taken at home. `(null)`
  can also mean the file isn't indexed yet, so say "none found", not "none".
  To leave it out, the user exports from Photos with Location Information
  unchecked.

## 3. Write the listing
Look at the photo, then propose:
- **Title:** short and specific, not a caption.
- **Description:** one to three sentences in the user's voice. Only facts you
  can see, that the photo's details give, or that the user told you.
- **Tags:** 10 to 15, from specific to general (subject, place, light, style).
- **Category**, and the **place** only if the user wants it shown.

Revise until the user is happy.

## 4. Hand over
1. Give the title, description and tags each in its own code block, to copy.
2. When the user is ready, on a Mac show the file and open the site:
   `open -R <file>` and `open https://500px.com/upload`.
3. The user drags the file in, pastes the text and submits. Don't say it's
   posted until they tell you.

For the same photo in a blog post, use the `blog` skill: it uploads its own copy.
