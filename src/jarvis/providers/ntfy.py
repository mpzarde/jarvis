"""`ntfy` notify provider: push notifications through an ntfy server (ntfy.sh or your own).

Install the ntfy app on a phone or desktop and subscribe to a topic. Anyone who
knows a topic on a public server can post to it, so the topic is kept as a
secret, like a password. A self-hosted server can also require a token.

Config:
    [notify.phone]
    type = "ntfy"
    server = "https://ntfy.sh"                 # default
    topic = "keychain:jarvis/notify.phone"     # set with: jarvis setup secret notify.phone
    priority = "default"                       # min, low, default, high, urgent

Deliveries name it as `notify.phone:me`. It has one destination, its topic.
"""

from __future__ import annotations

from typing import Any

from .. import http
from ..categories import ProviderError, Sender
from ..contract import Field, Preset
from ..registry import provider_type
from ..secrets import is_ref, resolve

PRIORITIES = {"min": 1, "low": 2, "default": 3, "high": 4, "urgent": 5}
MAX_MESSAGE_BYTES = 4000  # ntfy turns longer messages into attachments


def truncate_utf8(text: str, limit: int) -> str:
    """Cut text to at most `limit` UTF-8 bytes, on a character boundary, marking the cut."""
    data = text.encode()
    if len(data) <= limit:
        return text
    marker = "\n…"
    return data[: limit - len(marker.encode())].decode(errors="ignore").rstrip() + marker


def publish_payload(topic: str, subject: str, body: str, priority: str) -> dict[str, Any]:
    """The JSON ntfy accepts at its root URL."""
    return {
        "topic": topic,
        "title": subject[:250],
        "message": truncate_utf8(body.strip(), MAX_MESSAGE_BYTES),
        "priority": PRIORITIES[priority],
        "markdown": True,
    }


@provider_type("ntfy", categories={"notify"})
class Ntfy(Sender):
    """Push notifications to your phone or desktop through ntfy."""

    fields = (
        Field("server", "ntfy server URL", default="https://ntfy.sh", example="https://ntfy.sh"),
        Field(
            "topic",
            "The topic you subscribed to in the ntfy app. Pick a long, hard-to-guess name.",
            kind="secret",
            required=True,
        ),
        Field("token", "Access token, only for a server that requires one", kind="secret"),
        Field(
            "priority",
            "How insistent notifications are",
            kind="choice",
            choices=tuple(PRIORITIES),
            default="default",
        ),
    )
    presets = (
        Preset(
            "ntfy.sh",
            "The free public server",
            {"server": "https://ntfy.sh"},
            secret_help=(
                "Install the ntfy app (https://ntfy.sh, iOS, Android or desktop), subscribe to a "
                "new topic with a long, hard-to-guess name such as jarvis-<random words>, then "
                "enter that topic name here. Anyone who knows it can send you notifications."
            ),
        ),
        Preset(
            "self-hosted",
            "Your own ntfy server",
            {"server": "https://ntfy.example.com"},
            secret_help="Enter the topic you subscribed to in the ntfy app.",
        ),
    )

    def _value(self, key: str) -> str | None:
        value = self.option(key)
        if not value:
            return None
        return resolve(value) if is_ref(value) else str(value)

    @property
    def server(self) -> str:
        return str(self.option("server") or "https://ntfy.sh").rstrip("/")

    def _headers(self) -> dict[str, str]:
        token = self._value("token")
        return {"Authorization": f"Bearer {token}"} if token else {}

    def destination(self, name: str) -> str:
        if name != "me":
            raise ProviderError(f"{self.name} has one destination, its topic: use {self.name}:me")
        topic = self._value("topic")
        if not topic:
            raise ProviderError(f"{self.name}: no topic set (jarvis setup secret {self.name})")
        return topic

    def check(self) -> str:
        self.destination("me")  # the topic resolves
        resp = http.request("GET", f"{self.server}/v1/health", headers=self._headers(), timeout=15)
        if resp.status != 200:
            raise ProviderError(f"{self.server}: {http.error_text(resp)}")
        return f"ok ({self.server})"

    def send(self, destination: str, subject: str, body: str) -> dict[str, Any]:
        topic = self.destination(destination)
        priority = str(self.option("priority") or "default")
        if priority not in PRIORITIES:
            raise ProviderError(f"{self.name}: priority must be one of {list(PRIORITIES)}")
        resp = http.request(
            "POST",
            self.server,
            headers=self._headers(),
            json_body=publish_payload(topic, subject, body, priority),
        )
        if resp.status != 200:
            raise ProviderError(f"{self.name}: {http.error_text(resp)}")
        return {"destination": destination, "id": (resp.json() or {}).get("id")}
