"""Shared fixtures: fake provider types so the core is tested without servers."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from jarvis import config as config_mod
from jarvis.categories import ProviderError, Sender, Source
from jarvis.core import Jarvis
from jarvis.items import Item
from jarvis.registry import provider_type

SENT: list[dict] = []
ACTED: list[dict] = []


@provider_type("fake-mail", categories={"mail"})
class FakeMail(Source, Sender):
    actions = ("archive", "junk")

    def list(self, since: datetime, until: datetime) -> list[Item]:
        if self.option("fail"):
            raise ProviderError("boom")
        return [
            Item(
                category="mail",
                provider=self.name,
                id="1",
                title="Invoice due",
                date="2026-12-06T08:00:00+00:00",
                actions=list(self.actions),
            ),
            Item(
                category="mail",
                provider=self.name,
                id="2",
                title="Newsletter",
                date="2026-12-06T07:00:00+00:00",
                actions=list(self.actions),
            ),
        ]

    def read(self, item_id: str) -> dict:
        return {"text": f"body of {item_id}"}

    def act(self, action: str, ids: list[str]) -> list[dict]:
        ACTED.append({"provider": self.name, "action": action, "ids": ids})
        return [{"id": i, "ok": True} for i in ids]

    def send(self, destination: str, subject: str, body: str) -> dict:
        address = self.destination(destination)
        SENT.append({"to": address, "subject": subject, "body": body})
        return {"destination": destination}


@provider_type("fake-cal", categories={"calendar"})
class FakeCalendar(Source):
    def list(self, since, until):
        return [
            Item(
                category="calendar",
                provider=self.name,
                id="e1",
                title="Dentist",
                start="2026-12-06T09:30:00-05:00",
            )
        ]

    def read(self, item_id):
        return {"title": "Dentist"}


def make_config(tmp_path: Path, text: str) -> config_mod.Config:
    path = tmp_path / "config.toml"
    path.write_text(text.replace("{tmp}", str(tmp_path)))
    return config_mod.load(path)


BASE = """
mode = "suggest"
timezone = "America/Toronto"
state_dir = "{tmp}/state"

[mail.home]
type = "fake-mail"
destinations = { me = "me@example.com" }

[calendar.personal]
type = "fake-cal"

[store.local]
type = "folder"
path = "{tmp}/store"

[deliver.morning]
to = ["mail.home:me"]
file = ["store.local"]
"""


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    SENT.clear()
    ACTED.clear()
    monkeypatch.delenv("JARVIS_MODE", raising=False)


@pytest.fixture
def jarvis(tmp_path) -> Jarvis:
    return Jarvis(make_config(tmp_path, BASE))
