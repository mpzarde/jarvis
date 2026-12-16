import json

import pytest

from conftest import BASE, POSTED, make_config
from jarvis.core import Jarvis, JarvisError


def test_publish_posts_and_logs(jarvis, tmp_path):
    r = jarvis.publish("publish.blog", " Hello ", "Body text", draft=False)
    assert r == {
        "destination": "publish.blog",
        "id": "1",
        "url": "https://blog.example/1",
        "draft": False,
    }
    assert POSTED == [
        {"to": "publish.blog", "title": "Hello", "body": "Body text\n", "draft": False}
    ]
    log = [
        json.loads(line)
        for line in (tmp_path / "state" / "published.jsonl").read_text().splitlines()
    ]
    assert log[0]["op"] == "publish" and log[0]["url"] == "https://blog.example/1"


def test_draft_is_passed_through(jarvis):
    assert jarvis.publish("publish.blog", "T", "B", draft=True)["draft"] is True
    assert POSTED[0]["draft"] is True


@pytest.mark.parametrize(
    ("destination", "title", "body", "error"),
    [
        ("publish.other", "T", "B", "unknown destination 'publish.other'"),
        ("https://evil.example", "T", "B", "unknown destination"),
        ("publish.blog", "  ", "B", "title is empty"),
        ("publish.blog", "T", "\n", "body is empty"),
    ],
)
def test_publish_refuses(jarvis, destination, title, body, error):
    with pytest.raises(JarvisError, match=error):
        jarvis.publish(destination, title, body)
    assert POSTED == []


def test_provider_failure_is_reported_and_not_logged(tmp_path):
    j = Jarvis(make_config(tmp_path, BASE + "fail = true\n"))
    with pytest.raises(JarvisError, match="publish.blog: boom"):
        j.publish("publish.blog", "T", "B")
    assert not (tmp_path / "state" / "published.jsonl").exists()


def test_broken_instance_does_not_take_others_down(tmp_path):
    j = Jarvis(make_config(tmp_path, BASE + '\n[publish.bad]\ntype = "nope"\n'))
    rows = {r["name"]: r for r in j.providers(check=True)}
    assert rows["publish.bad"]["status"] == "broken"
    assert rows["publish.blog"]["status"] == "ok"
    assert j.destinations() == ["publish.blog"]
    with pytest.raises(JarvisError, match="broken"):
        j.publish("publish.bad", "T", "B")


def test_disabled_instance_is_not_a_destination(tmp_path):
    j = Jarvis(make_config(tmp_path, BASE + "enabled = false\n"))
    assert j.destinations() == []
    assert j.providers()[0]["status"] == "disabled"
