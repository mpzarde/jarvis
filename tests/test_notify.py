import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from conftest import BASE, make_config
from jarvis import http
from jarvis.categories import ProviderError
from jarvis.core import Jarvis, JarvisError
from jarvis.providers import discord, ntfy

TZ = ZoneInfo("America/Toronto")


class FakeHTTP:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, method, url, headers, data, timeout):
        body = json.loads(data) if data else None
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        for (m, prefix), reply in self.routes.items():
            if m == method and url.startswith(prefix):
                status, payload = reply(body) if callable(reply) else reply
                return http.Response(status, {}, json.dumps(payload).encode())
        return http.Response(404, {}, b'{"message": "Unknown"}')


@pytest.fixture
def fake_http(monkeypatch):
    def install(routes):
        fake = FakeHTTP(routes)
        monkeypatch.setattr(http, "transport", fake)
        return fake

    return install


@pytest.fixture
def secrets_env(monkeypatch):
    monkeypatch.setenv("NTFY_TOPIC", "jarvis-secret-topic")
    monkeypatch.setenv("DISCORD_TOKEN", "bot-token")


NTFY = """
[notify.phone]
type = "ntfy"
topic = "env:NTFY_TOPIC"
priority = "high"

[deliver.alerts]
to = ["notify.phone:me"]
file = ["store.local"]
"""


def test_ntfy_delivers_and_files(tmp_path, fake_http, secrets_env):
    fake = fake_http({("POST", "https://ntfy.sh"): (200, {"id": "abc"})})
    j = Jarvis(make_config(tmp_path, BASE + NTFY))
    result = j.deliver("alerts", "Bank needs a reply", "**Today**: call back about the card.")
    assert result["sent"] == [
        {"to": "notify.phone:me", "ok": True, "destination": "me", "id": "abc"}
    ]
    body = fake.calls[0]["body"]
    assert body == {
        "topic": "jarvis-secret-topic",
        "title": "Bank needs a reply",
        "message": "**Today**: call back about the card.",
        "priority": 4,
        "markdown": True,
    }
    assert result["filed"][0]["ok"]


def test_ntfy_token_and_errors(tmp_path, fake_http, secrets_env, monkeypatch):
    monkeypatch.setenv("NTFY_TOKEN", "tk_1")
    fake = fake_http({("POST", "https://ntfy.example.com"): (403, {"error": "forbidden"})})
    text = BASE + NTFY.replace(
        'priority = "high"', 'server = "https://ntfy.example.com/"\ntoken = "env:NTFY_TOKEN"'
    )
    j = Jarvis(make_config(tmp_path, text))
    result = j.deliver("alerts", "x", "y")
    assert result["sent"][0]["ok"] is False and "forbidden" in result["sent"][0]["error"]
    assert fake.calls[0]["headers"]["Authorization"] == "Bearer tk_1"
    assert "tk_1" not in result["sent"][0]["error"]


def test_ntfy_one_destination(tmp_path, secrets_env):
    j = Jarvis(make_config(tmp_path, BASE + NTFY))
    with pytest.raises(ProviderError, match="notify.phone:me"):
        j.provider("notify.phone").destination("family")


def test_ntfy_is_not_an_input(tmp_path, secrets_env):
    j = Jarvis(make_config(tmp_path, BASE + NTFY))
    with pytest.raises(JarvisError, match="not input categories"):
        j.gather(categories=["notify"])


def test_ntfy_truncates_on_utf8_boundary():
    text = "é" * 5000
    out = ntfy.truncate_utf8(text, 4000)
    assert len(out.encode()) <= 4000 and out.endswith("…")


def test_ntfy_check(tmp_path, fake_http, secrets_env):
    fake_http({("GET", "https://ntfy.sh/v1/health"): (200, {"healthy": True})})
    j = Jarvis(make_config(tmp_path, BASE + NTFY))
    assert j.provider("notify.phone").check() == "ok (https://ntfy.sh)"


# ----- discord ------------------------------------------------------------------------

DISCORD = """
[messenger.discord]
type = "discord"
token = "env:DISCORD_TOKEN"
channels = { family = "100" }
destinations = { me = "200" }

[deliver.chat]
to = ["messenger.discord:me"]
file = ["store.local"]
"""

MESSAGES = [
    {
        "id": "13",
        "channel_id": "100",
        "content": "too new",
        "timestamp": "2099-01-01T00:00:00+00:00",
        "author": {"id": "7", "username": "sam"},
    },
    {
        "id": "12",
        "channel_id": "100",
        "content": "Dinner Sunday?\nBring dessert",
        "timestamp": "2026-12-06T15:00:00+00:00",
        "author": {"id": "7", "username": "sam", "global_name": "Sam"},
    },
    {
        "id": "11",
        "channel_id": "100",
        "content": "my own brief",
        "timestamp": "2026-12-06T14:00:00+00:00",
        "author": {"id": "99", "username": "jarvis-bot"},
    },
    {
        "id": "10",
        "channel_id": "100",
        "content": "old",
        "timestamp": "2026-12-01T00:00:00+00:00",
        "author": {"id": "7", "username": "sam"},
    },
]

API = discord.API


def discord_routes(extra=None):
    return {  # first matching prefix wins, so the more specific routes come first
        **(extra or {}),
        ("GET", f"{API}/users/@me"): (200, {"id": "99", "username": "jarvis-bot"}),
        ("GET", f"{API}/channels/100/messages/12"): (200, MESSAGES[1]),
        ("GET", f"{API}/channels/100/messages"): (200, MESSAGES),
        ("GET", f"{API}/channels/100"): (200, {"id": "100", "guild_id": "555"}),
    }


def test_discord_lists_window_and_skips_own_messages(tmp_path, fake_http, secrets_env):
    fake = fake_http(discord_routes())
    j = Jarvis(make_config(tmp_path, BASE + DISCORD))
    items = j.provider("messenger.discord").list(
        datetime(2026, 12, 6, tzinfo=TZ), datetime(2026, 12, 7, tzinfo=TZ)
    )
    assert [i.id for i in items] == ["100.12"]
    item = items[0].to_dict()
    assert item["title"] == "Dinner Sunday?" and item["from"] == "Sam"
    assert item["url"] == "https://discord.com/channels/555/100/12"
    assert item["meta"]["channel"] == "family"
    assert fake.calls[0]["headers"]["Authorization"] == "Bot bot-token"


def test_discord_read(tmp_path, fake_http, secrets_env):
    fake_http(discord_routes())
    j = Jarvis(make_config(tmp_path, BASE + DISCORD))
    detail = j.read("messenger.discord", "100.12")
    assert detail["text"] == "Dinner Sunday?\nBring dessert" and "note" in detail


def test_discord_send_never_pings_and_splits(tmp_path, fake_http, secrets_env):
    fake = fake_http(discord_routes({("POST", f"{API}/channels/200/messages"): (200, {"id": "1"})}))
    j = Jarvis(make_config(tmp_path, BASE + DISCORD))
    body = "\n".join(f"line {n} @everyone" for n in range(400))
    result = j.deliver("chat", "Morning brief", body)
    assert result["sent"][0]["ok"] and result["sent"][0]["messages"] > 1
    posts = [c["body"] for c in fake.calls if c["method"] == "POST"]
    assert all(p["allowed_mentions"] == {"parse": []} for p in posts)
    assert all(len(p["content"]) <= 2000 for p in posts)
    assert posts[0]["content"].startswith("**Morning brief**")


def test_discord_send_only_to_named_destinations(tmp_path, fake_http, secrets_env):
    fake_http(discord_routes())
    j = Jarvis(make_config(tmp_path, BASE + DISCORD))
    with pytest.raises(ProviderError, match="unknown destination"):
        j.provider("messenger.discord").send("family", "x", "y")


def test_discord_discover_suggests_text_channels(tmp_path, fake_http, secrets_env):
    fake_http(
        discord_routes(
            {
                ("GET", f"{API}/users/@me/guilds"): (200, [{"id": "555", "name": "Home"}]),
                ("GET", f"{API}/guilds/555/channels"): (
                    200,
                    [
                        {"id": "100", "name": "family", "type": 0},
                        {"id": "101", "name": "Voice", "type": 2},
                    ],
                ),
            }
        )
    )
    j = Jarvis(make_config(tmp_path, BASE + DISCORD))
    found = j.provider("messenger.discord").discover()
    assert found["suggest"] == {"channels": {"family": "100"}}


def test_discord_missing_access_hint(tmp_path, fake_http, secrets_env):
    fake_http(
        {
            ("GET", f"{API}/users/@me"): (200, {"id": "99"}),
            ("GET", f"{API}/channels/100"): (403, {"message": "Missing Access"}),
        }
    )
    j = Jarvis(make_config(tmp_path, BASE + DISCORD))
    with pytest.raises(ProviderError, match="Missing Access.*is the bot in that server"):
        j.provider("messenger.discord").check()


def test_split_message():
    assert discord.split_message("S", "a\nb") == ["**S**\na\nb"]
    parts = discord.split_message("", "x" * 4500)
    assert [len(p) for p in parts] == [2000, 2000, 500]
    many = discord.split_message("", "\n".join("y" * 1999 for _ in range(10)))
    assert len(many) == discord.MAX_PARTS and "cut" in many[-1]
