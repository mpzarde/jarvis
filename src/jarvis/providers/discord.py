"""`discord` messenger provider: a Discord bot that reads chosen channels and posts to named ones.

Uses Discord's documented bot API (https://discord.com/developers/docs). A bot
sees only servers it has been invited to and channels it may read; it cannot read
your private DMs with other people (that would need a user token, which Discord
forbids for automation).

Setup:
1. https://discord.com/developers/applications → New Application → Bot → Reset
   Token (that's the secret). Turn on "Message Content Intent" on the same page,
   or messages arrive with empty text.
2. OAuth2 → URL Generator: scope `bot`, permissions View Channels, Read Message
   History, Send Messages. Open the URL and add the bot to your server.
3. `jarvis setup discover messenger.discord --apply` lists the channels it can see.

Config:
    [messenger.discord]
    type = "discord"
    token = "keychain:jarvis/messenger.discord"
    channels = { family = "123...", work = "456..." }   # read by gather
    destinations = { me = "789..." }                    # where deliver may post

Item ids are "<channel id>.<message id>".
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from .. import http
from ..categories import ProviderError, Sender, Source
from ..contract import Field, Preset
from ..items import Item
from ..registry import provider_type

API = "https://discord.com/api/v10"
MAX_CHARS = 2000  # Discord's message limit
MAX_PARTS = 5
MAX_PAGES = 5  # 500 messages per channel per gather
TEXT_CHANNEL_TYPES = {0, 5}  # text, announcement


def split_message(subject: str, body: str, limit: int = MAX_CHARS) -> list[str]:
    """Split a delivery into Discord-sized messages, on line breaks where possible."""
    text = f"**{subject.strip()}**\n{body.strip()}" if subject.strip() else body.strip()
    parts: list[str] = []
    current = ""
    for line in text.splitlines():
        while len(line) > limit:  # a single overlong line
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:limit])
            line = line[limit:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            parts.append(current)
            current = line
        else:
            current = candidate
    if current:
        parts.append(current)
    if len(parts) > MAX_PARTS:
        parts = parts[:MAX_PARTS]
        parts[-1] = parts[-1][: limit - 40] + "\n… (cut; the full text is in Jarvis's store)"
    return parts


def parse_message(
    message: dict[str, Any], channel_name: str, guild_id: str | None, provider: str, category: str
) -> Item:
    """One Discord message as an Item."""
    author = message.get("author") or {}
    content = (message.get("content") or "").strip()
    attachments = message.get("attachments") or []
    if not content and attachments:
        content = "[" + ", ".join(a.get("filename", "file") for a in attachments) + "]"
    first = content.splitlines()[0] if content else "(no text)"
    channel_id = message.get("channel_id", "")
    meta: dict[str, Any] = {"channel": channel_name}
    if attachments:
        meta["attachments"] = len(attachments)
    if message.get("mention_everyone") or message.get("mentions"):
        meta["mentions"] = True
    return Item(
        category=category,
        provider=provider,
        id=f"{channel_id}.{message['id']}",
        title=first[:120],
        sender=author.get("global_name") or author.get("username"),
        date=message.get("timestamp"),
        snippet=content[:300],
        url=f"https://discord.com/channels/{guild_id or '@me'}/{channel_id}/{message['id']}",
        meta=meta,
    )


def _when(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(UTC)


@provider_type("discord", categories={"messenger"})
class Discord(Source, Sender):
    """Discord through a bot: read chosen channels, post to named destinations."""

    fields = (
        Field("token", "Bot token from the Discord developer portal", kind="secret", required=True),
        Field(
            "channels",
            "Channels to read, name → channel id",
            kind="map",
            example={"family": "123456789012345678"},
        ),
        Field(
            "destinations",
            "Channels deliveries may post to, name → channel id",
            kind="map",
            example={"me": "123456789012345678"},
        ),
        Field("max_items", "Most messages per channel per gather", kind="int", default=100),
    )
    presets = (
        Preset(
            "bot",
            "A Discord bot you create and add to your server",
            {},
            secret_help=(
                "Create an application at https://discord.com/developers/applications, open "
                "Bot, press Reset Token and copy it here. On the same page turn on Message "
                "Content Intent. Then add the bot to your server from OAuth2 → URL Generator "
                "(scope: bot; permissions: View Channels, Read Message History, Send Messages)."
            ),
        ),
    )

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        self._me: str | None = None
        self._guilds: dict[str, str | None] = {}

    def _call(self, method: str, path: str, body: Any = None) -> Any:
        headers = {"Authorization": f"Bot {self.secret('token')}"}
        for _ in range(2):
            resp = http.request(method, API + path, headers=headers, json_body=body)
            if resp.status == 429:  # rate limited: wait briefly once
                wait = float((resp.json() or {}).get("retry_after", 1))
                if wait > 5:
                    break
                time.sleep(wait)
                continue
            if resp.status >= 400:
                hint = (
                    " (is the bot in that server, with access to the channel?)"
                    if resp.status in (403, 404)
                    else ""
                )
                raise ProviderError(f"{self.name}: {http.error_text(resp)}{hint}")
            return resp.json()
        raise ProviderError(f"{self.name}: rate limited by Discord; try again later")

    def _bot_id(self) -> str:
        if self._me is None:
            self._me = str(self._call("GET", "/users/@me")["id"])
        return self._me

    def _guild(self, channel_id: str) -> str | None:
        if channel_id not in self._guilds:
            self._guilds[channel_id] = self._call("GET", f"/channels/{channel_id}").get("guild_id")
        return self._guilds[channel_id]

    # ----- setup -------------------------------------------------------------

    def check(self) -> str:
        me = self._call("GET", "/users/@me")
        self._me = str(me["id"])
        channels = self.option("channels") or {}
        for name, channel_id in channels.items():
            try:
                self._call("GET", f"/channels/{channel_id}")
            except ProviderError as exc:
                raise ProviderError(f"channel {name!r}: {exc}") from None
        return f"ok (bot {me.get('username')}, {len(channels)} channels)"

    def discover(self) -> dict[str, Any]:
        found: dict[str, str] = {}
        servers = []
        for guild in self._call("GET", "/users/@me/guilds"):
            servers.append(guild.get("name"))
            for channel in self._call("GET", f"/guilds/{guild['id']}/channels"):
                if channel.get("type") in TEXT_CHANNEL_TYPES:
                    key = str(channel.get("name"))
                    if key in found:
                        key = f"{guild.get('name')}-{key}"
                    found[key] = str(channel["id"])
        if not servers:
            raise ProviderError(
                f"{self.name}: the bot is in no server yet; add it from the developer portal "
                "(OAuth2 → URL Generator, scope bot)"
            )
        return {
            "suggest": {"channels": found},
            "info": {
                "servers": servers,
                "note": "Ask the user which channels to read; keep only those in `channels`. "
                "Destinations (where Jarvis may post) are never set automatically.",
            },
        }

    # ----- Source ------------------------------------------------------------

    def list(self, since: datetime, until: datetime) -> list[Item]:
        channels = self.option("channels") or {}
        if not channels:
            raise ProviderError(
                f"{self.name}: no channels to read (jarvis setup discover {self.name})"
            )
        limit = int(self.option("max_items", 100))
        bot = self._bot_id()
        start, end = since.astimezone(UTC), until.astimezone(UTC)
        items: list[Item] = []
        for name, channel_id in channels.items():
            guild = self._guild(str(channel_id))
            kept: list[Item] = []
            before = None
            for _ in range(MAX_PAGES):
                query = "?limit=100" + (f"&before={before}" if before else "")
                page = self._call("GET", f"/channels/{channel_id}/messages{query}")
                if not page:
                    break
                for message in page:  # newest first
                    when = _when(message["timestamp"])
                    if when >= end or str((message.get("author") or {}).get("id")) == bot:
                        continue
                    if when < start:
                        break
                    kept.append(parse_message(message, name, guild, self.name, self.category))
                before = page[-1]["id"]
                if _when(page[-1]["timestamp"]) < start or len(kept) >= limit:
                    break
            items.extend(kept[:limit])
        return items

    def read(self, item_id: str) -> dict[str, Any]:
        channel_id, _, message_id = item_id.partition(".")
        if not message_id:
            raise ProviderError(f"{self.name}: ids look like <channel>.<message>, got {item_id!r}")
        message = self._call("GET", f"/channels/{channel_id}/messages/{message_id}")
        names = {str(v): k for k, v in (self.option("channels") or {}).items()}
        item = parse_message(
            message,
            names.get(channel_id, channel_id),
            self._guild(channel_id),
            self.name,
            self.category,
        )
        detail = item.to_dict()
        detail["text"] = message.get("content") or ""
        detail["attachments"] = [
            {"filename": a.get("filename"), "url": a.get("url")}
            for a in message.get("attachments") or []
        ]
        return detail

    # ----- Sender ------------------------------------------------------------

    def send(self, destination: str, subject: str, body: str) -> dict[str, Any]:
        channel_id = self.destination(destination)
        ids = []
        for part in split_message(subject, body):
            sent = self._call(
                "POST",
                f"/channels/{channel_id}/messages",
                # Never ping anyone: no @everyone, roles or users from the text.
                {"content": part, "allowed_mentions": {"parse": []}},
            )
            ids.append(sent.get("id"))
        return {"destination": destination, "messages": len(ids)}
