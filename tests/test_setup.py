import os
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from jarvis import secret_entry
from jarvis import setup as s
from jarvis.cli import main


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    # Never touch the real keyring or open a browser in tests.
    monkeypatch.setattr(secret_entry, "keyring_usable", lambda: False)
    monkeypatch.setattr(secret_entry.webbrowser, "open", lambda url: False)
    path = tmp_path / "jarvis" / "config.toml"
    s.init(path, "America/Toronto")
    yield path
    for key in list(os.environ):
        if key.startswith("JARVIS_PUBLISH_"):
            del os.environ[key]


def data(path):
    return tomllib.loads(path.read_text())


def test_init_is_empty_and_idempotent(cfg):
    assert data(cfg) == {"timezone": "America/Toronto"}
    assert s.init(cfg)["created"] is False
    assert any("setup add publish" in n for n in s.status(cfg)["next"])


def test_types_describe_contracts():
    out = s.types("publish")
    assert "publish" in out["categories"]
    writeas = next(t for t in out["types"] if t["type"] == "writeas")
    assert {p["name"] for p in writeas["presets"]} == {"write.as", "writefreely"}
    assert any(f["name"] == "token" and f["kind"] == "secret" for f in writeas["fields"])
    assert writeas["can_discover"]


def test_add_points_the_user_to_login(cfg):
    r = s.add(cfg, "publish.blog", "writeas", "write.as", {"collection": "mine"})
    assert "jarvis setup login publish.blog" in r["tell_user"]
    blog = data(cfg)["publish"]["blog"]
    assert blog == {
        "type": "writeas",
        "site": "https://write.as",
        "collection": "mine",
        "token": "env:JARVIS_PUBLISH_BLOG_TOKEN",
    }
    st = s.status(cfg)
    row = st["instances"][0]
    assert row["missing_secrets"][0]["field"] == "token"


def test_add_reports_missing_required(cfg):
    r = s.add(cfg, "publish.x", "writeas", None, {})
    assert {m["field"] for m in r["missing"]} == {"collection"}


@pytest.mark.parametrize(
    ("instance", "ptype", "sets", "error"),
    [
        ("publish.g", "writeas", {"token": "abc"}, "is a secret"),
        ("publish.g", "writeas", {"colour": "red"}, "has no option"),
        ("publish.g", "nope", {}, "unknown provider type"),
        ("mail.g", "writeas", {}, "instance must be"),
    ],
)
def test_add_rejects(cfg, instance, ptype, sets, error):
    with pytest.raises(s.SetupError, match=error):
        s.add(cfg, instance, ptype, None, sets)


def test_add_duplicate(cfg):
    s.add(cfg, "publish.g", "writeas", None, {"collection": "a"})
    with pytest.raises(s.SetupError, match="already exists"):
        s.add(cfg, "publish.g", "writeas", None, {"collection": "a"})


def test_set_disable_enable_remove_keeps_backup(cfg):
    s.add(cfg, "publish.g", "writeas", None, {"collection": "a"})
    s.set_options(cfg, "publish.g", {"blog_url": "https://blog.example"})
    assert data(cfg)["publish"]["g"]["blog_url"] == "https://blog.example"
    s.enable(cfg, "publish.g", False)
    assert data(cfg)["publish"]["g"]["enabled"] is False
    s.enable(cfg, "publish.g", True)
    assert "enabled" not in data(cfg)["publish"]["g"]
    r = s.remove(cfg, "publish.g")
    assert "publish" not in data(cfg)
    assert "[publish.g]" in Path(r["backup"]).read_text()


def test_retired_entries_are_listed_and_removable(cfg):
    cfg.write_text(
        'mode = "act"\n'
        + cfg.read_text()
        + '\n[mail.gmail]\ntype = "imap"\n\n[deliver.morning]\nto = ["mail.gmail:me"]\n'
    )
    st = s.status(cfg)
    assert set(st["retired"]) == {"mode", "mail.gmail", "deliver.morning"}
    assert "jarvis setup remove mail.gmail" in st["next"]
    for name in st["retired"]:
        s.remove(cfg, name)
    assert data(cfg) == {"timezone": "America/Toronto"}
    assert "retired" not in s.status(cfg)


def test_comments_survive_edits(cfg):
    cfg.write_text("# my note\n" + cfg.read_text())
    s.add(cfg, "publish.g", "writeas", None, {"collection": "a"})
    assert cfg.read_text().startswith("# my note")


def test_unknown_option_breaks_instance(cfg):
    cfg.write_text(
        cfg.read_text() + '\n[publish.g]\ntype = "writeas"\ncollection = "a"\n'
        'token = "env:X"\ncolor = "red"\n'
    )
    row = s.status(cfg)["instances"][0]
    assert row["status"] == "broken" and "unknown option 'color'" in row["error"]


def test_secret_form_end_to_end(cfg, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    s.add(cfg, "publish.g", "writeas", "write.as", {"collection": "a"})
    r = s.secret(cfg, "publish.g", None, wait=False, timeout=5)
    assert r["set"] is False and "jarvis setup login" in r["tell_user"]
    url = r["form"]["url"]
    with pytest.raises(urllib.error.HTTPError):  # wrong token
        urllib.request.urlopen(url.rsplit("/", 1)[0] + "/wrong", timeout=5)
    page = urllib.request.urlopen(url, timeout=5).read().decode()
    assert "publish.g" in page and "token" in page
    body = urllib.parse.urlencode({"secret": "tok-123"}).encode()
    assert b"Saved" in urllib.request.urlopen(url, data=body, timeout=5).read()
    assert s.secret(cfg, "publish.g", None, wait=True, timeout=5)["set"] is True
    env = (cfg.parent / ".env").read_text()
    assert "JARVIS_PUBLISH_G_TOKEN=tok-123" in env
    assert oct((cfg.parent / ".env").stat().st_mode)[-3:] == "600"
    assert "tok-123" not in cfg.read_text()


def test_login_keeps_only_the_token(cfg, fake_http):
    fake_http.routes[("POST", "https://write.as/api/auth/login")] = (
        200,
        {"code": 200, "data": {"access_token": "tok-xyz", "user": {"username": "me"}}},
    )
    s.add(cfg, "publish.blog", "writeas", "write.as", {"collection": "mine"})
    r = s.login(cfg, "publish.blog", "me", "hunter2")
    assert r["set"] is True
    assert fake_http.calls[0]["json"] == {"alias": "me", "pass": "hunter2"}
    env = (cfg.parent / ".env").read_text()
    assert "JARVIS_PUBLISH_BLOG_TOKEN=tok-xyz" in env
    assert "hunter2" not in env and "hunter2" not in cfg.read_text()


def test_login_failure_is_a_setup_error(cfg, fake_http):
    fake_http.routes[("POST", "https://write.as/api/auth/login")] = (
        401,
        {"code": 401, "error_msg": "Incorrect password."},
    )
    s.add(cfg, "publish.blog", "writeas", "write.as", {"collection": "mine"})
    with pytest.raises(s.SetupError, match="HTTP 401"):
        s.login(cfg, "publish.blog", "me", "wrong")


def test_cli_login_refuses_without_a_terminal(cfg, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    s.add(cfg, "publish.blog", "writeas", "write.as", {"collection": "mine"})
    assert main(["--config", str(cfg), "setup", "login", "publish.blog"]) == 2
    assert "needs a terminal" in capsys.readouterr().out


def test_cli_setup_errors_are_json(cfg, capsys):
    assert main(["--config", str(cfg), "setup", "add", "publish.g", "--type", "nope"]) == 2
    assert '"ok": false' in capsys.readouterr().out


def test_several_blogs_side_by_side(cfg):
    for name in ("personal", "fiction"):
        s.add(cfg, f"publish.{name}", "writeas", "write.as", {"collection": name})
    assert len({s._secret_ref(f"publish.{n}", "token") for n in ("personal", "fiction")}) == 2
    assert {r["name"] for r in s.status(cfg)["instances"]} == {
        "publish.personal",
        "publish.fiction",
    }
