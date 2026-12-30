"""Shared fixtures: a fake publisher and a fake HTTP transport, so nothing touches
the network, a real account or the real keyring."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jarvis import config as config_mod
from jarvis import http
from jarvis.categories import ProviderError, Publisher
from jarvis.core import Jarvis
from jarvis.registry import provider_type

POSTED: list[dict] = []


@provider_type("fake-blog", categories={"publish"})
class FakeBlog(Publisher):
    def publish(self, title: str, body: str, draft: bool) -> dict:
        if self.option("fail"):
            raise ProviderError("boom")
        POSTED.append({"to": self.name, "title": title, "body": body, "draft": draft})
        return {
            "id": str(len(POSTED)),
            "url": f"https://blog.example/{len(POSTED)}",
            "draft": draft,
        }


def make_config(tmp_path: Path, text: str) -> config_mod.Config:
    path = tmp_path / "config.toml"
    path.write_text(text.replace("{tmp}", str(tmp_path)))
    return config_mod.load(path)


BASE = """
timezone = "America/Toronto"
state_dir = "{tmp}/state"

[publish.blog]
type = "fake-blog"
"""


class FakeHTTP:
    """Records requests and answers from a {(method, url): (status, json)} table."""

    def __init__(self):
        self.routes: dict[tuple[str, str], tuple[int, object]] = {}
        self.calls: list[dict] = []

    def __call__(self, method, url, headers, data, timeout):
        is_form = headers.get("Content-Type", "").startswith("multipart/")
        sent = None if is_form else json.loads(data or b"null")
        self.calls.append(
            {"method": method, "url": url, "headers": headers, "json": sent, "data": data}
        )
        status, body = self.routes.get((method, url), (404, {"error_msg": "not found"}))
        return http.Response(status, {}, json.dumps(body).encode())


@pytest.fixture(autouse=True)
def _reset():
    POSTED.clear()


@pytest.fixture
def fake_http(monkeypatch) -> FakeHTTP:
    fake = FakeHTTP()
    monkeypatch.setattr(http, "transport", fake)
    return fake


@pytest.fixture
def jarvis(tmp_path) -> Jarvis:
    return Jarvis(make_config(tmp_path, BASE))
