import os
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from jarvis import secret_entry, skills
from jarvis import setup as s
from jarvis.cli import main


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    # Never touch the real keyring or open a browser in tests.
    monkeypatch.setattr(secret_entry, "keyring_usable", lambda: False)
    monkeypatch.setattr(secret_entry.webbrowser, "open", lambda url: False)
    path = tmp_path / "jarvis" / "config.toml"
    s.init(path, "America/Toronto")
    toml = path.read_text().replace(
        'path = "~/.local/share/jarvis/store"', f'path = "{tmp_path}/store"'
    )
    path.write_text(toml)
    yield path
    for key in list(os.environ):
        if key.startswith("JARVIS_MAIL_"):
            del os.environ[key]


def data(path):
    return tomllib.loads(path.read_text())


def test_init_is_suggest_mode_with_a_store(cfg):
    d = data(cfg)
    assert d["mode"] == "suggest" and d["timezone"] == "America/Toronto"
    assert d["store"]["local"]["type"] == "folder"
    assert s.init(cfg)["created"] is False  # idempotent


def test_types_describe_contracts():
    imap = next(t for t in s.types("mail")["types"] if t["type"] == "imap")
    assert {p["name"] for p in imap["presets"]} >= {"gmail", "icloud"}
    assert any(f["name"] == "password" and f["kind"] == "secret" for f in imap["fields"])
    assert imap["can_discover"] and imap["can_send"]


def test_add_with_preset_and_multiple_instances(cfg):
    r = s.add(
        cfg,
        "mail.gmail",
        "imap",
        "gmail",
        {"user": "a@gmail.com", "destinations.me": "a@gmail.com"},
    )
    assert "jarvis setup secret mail.gmail" in r["next"]
    assert "apppasswords" in r["secret_help"]
    s.add(cfg, "mail.work", "imap", "gmail", {"user": "b@work.example"})
    s.add(cfg, "mail.icloud", "imap", "icloud", {"user": "c@icloud.com"})
    mail = data(cfg)["mail"]
    assert set(mail) == {"gmail", "work", "icloud"}
    assert mail["gmail"]["archive"] == "[Gmail]/All Mail"
    assert mail["gmail"]["destinations"] == {"me": "a@gmail.com"}
    assert mail["gmail"]["password"] == "env:JARVIS_MAIL_GMAIL_PASSWORD"
    assert mail["icloud"]["smtp_port"] == 587


def test_add_reports_missing_required(cfg):
    r = s.add(cfg, "mail.x", "imap", "other", {})
    assert {m["field"] for m in r["missing"]} == {"host", "user"}


@pytest.mark.parametrize(
    ("instance", "ptype", "sets", "error"),
    [
        ("mail.g", "imap", {"password": "hunter2"}, "is a secret"),
        ("mail.g", "imap", {"colour": "red"}, "has no option"),
        ("store.g", "imap", {}, "not store"),
        ("mail.g", "nope", {}, "unknown provider type"),
        ("gadgets.g", "imap", {}, "instance must be"),
    ],
)
def test_add_rejects(cfg, instance, ptype, sets, error):
    with pytest.raises(s.SetupError, match=error):
        s.add(cfg, instance, ptype, None, sets)


def test_add_duplicate(cfg):
    s.add(cfg, "mail.g", "imap", "gmail", {"user": "a@x"})
    with pytest.raises(s.SetupError, match="already exists"):
        s.add(cfg, "mail.g", "imap", "gmail", {"user": "a@x"})


def test_set_merges_maps_and_removes(cfg):
    s.add(cfg, "mail.g", "imap", "gmail", {"user": "a@x", "destinations.me": "a@x"})
    s.set_options(cfg, "mail.g", {"destinations.boss": "b@x", "junk": ""})
    g = data(cfg)["mail"]["g"]
    assert g["destinations"] == {"me": "a@x", "boss": "b@x"}
    assert "junk" not in g


def test_disable_enable_remove_keeps_backup(cfg):
    s.add(cfg, "mail.g", "imap", "gmail", {"user": "a@x"})
    s.enable(cfg, "mail.g", False)
    assert data(cfg)["mail"]["g"]["enabled"] is False
    s.enable(cfg, "mail.g", True)
    assert "enabled" not in data(cfg)["mail"]["g"]
    r = s.remove(cfg, "mail.g")
    assert "mail" not in data(cfg)
    assert "[mail.g]" in Path(r["backup"]).read_text()


def test_comments_survive_edits(cfg):
    cfg.write_text("# my note\n" + cfg.read_text())
    s.add(cfg, "mail.g", "imap", "gmail", {"user": "a@x"})
    assert cfg.read_text().startswith("# my note")


def test_unknown_option_breaks_instance(cfg):
    cfg.write_text(
        cfg.read_text()
        + '\n[mail.g]\ntype = "imap"\nhost = "h"\nuser = "u"\npassword = "env:X"\ncolor = "red"\n'
    )
    row = next(i for i in s.status(cfg)["instances"] if i["name"] == "mail.g")
    assert row["status"] == "broken" and "unknown option 'color'" in row["error"]


def test_status_guides_next_steps(cfg):
    st = s.status(cfg)
    assert any("setup add mail" in n for n in st["next"])
    s.add(cfg, "mail.g", "imap", "gmail", {"user": "a@x", "destinations.me": "a@x"})
    st = s.status(cfg)
    g = next(i for i in st["instances"] if i["name"] == "mail.g")
    assert g["missing_secrets"][0]["field"] == "password"
    assert "jarvis setup secret mail.g" in st["next"]
    s.deliver(cfg, "morning", ["mail.g:me"], ["store.local"])
    assert not any("setup deliver" in n for n in s.status(cfg)["next"])


def test_secret_form_end_to_end(cfg, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    s.add(cfg, "mail.g", "imap", "gmail", {"user": "a@x"})
    r = s.secret(cfg, "mail.g", None, wait=False, timeout=5)
    assert r["set"] is False and "apppasswords" in r["tell_user"]
    url = r["form"]["url"]
    with pytest.raises(urllib.error.HTTPError):  # wrong token
        urllib.request.urlopen(url.rsplit("/", 1)[0] + "/wrong", timeout=5)
    page = urllib.request.urlopen(url, timeout=5).read().decode()
    assert "mail.g" in page and "password" in page
    body = urllib.parse.urlencode({"secret": "app-pass-123"}).encode()
    assert b"Saved" in urllib.request.urlopen(url, data=body, timeout=5).read()
    assert s.secret(cfg, "mail.g", None, wait=True, timeout=5)["set"] is True
    env = (cfg.parent / ".env").read_text()
    assert "JARVIS_MAIL_G_PASSWORD=app-pass-123" in env
    assert oct((cfg.parent / ".env").stat().st_mode)[-3:] == "600"
    assert "app-pass-123" not in cfg.read_text()


def test_mcp_snippets():
    out = s.mcp(None)
    assert out["claude"]["run"][:4] == ["claude", "mcp", "add", "--scope"]
    assert out["claude"]["run"][-1] == "serve"
    assert out["pi"]["skills_dir"] == "~/.agents/skills"
    assert "jarvis" in out["generic"]["mcpServers"]


def test_workflow_settings_and_delivery(cfg):
    s.add(cfg, "mail.g", "imap", "gmail", {"user": "a@x", "destinations.me": "a@x"})
    r = s.workflow(cfg, "morning", ["mail", "calendar"], "24h", "today", ["mail.g:me"], None)
    assert r["deliver"] == "morning" and r["sources"] == ["mail", "calendar"]
    d = data(cfg)
    assert d["workflow"]["morning"]["sources"] == ["mail", "calendar"]
    assert d["deliver"]["morning"] == {"to": ["mail.g:me"], "file": ["store.local"]}
    s.workflow(cfg, "morning", None, "72h", None, None, None)  # partial update keeps the rest
    d = data(cfg)
    assert d["workflow"]["morning"]["since"] == "72h"
    assert d["workflow"]["morning"]["sources"] == ["mail", "calendar"]
    assert "morning" in s.status(cfg)["workflows"]


def test_workflow_rejects_unknown_source(cfg):
    with pytest.raises(s.SetupError, match="not a category or an instance"):
        s.workflow(cfg, "morning", ["mail.nope"], None, None, None, None)


def test_first_run_connects_only_what_user_accepts(tmp_path, monkeypatch):
    from jarvis import agents

    fake = [agents.AGENTS["claude"], agents.AGENTS["pi"]]
    monkeypatch.setattr(agents, "detect", lambda: fake)
    calls = []
    monkeypatch.setattr(
        agents, "connect", lambda name: calls.append(name) or {"agent": name, "ok": True}
    )
    r = s.first_run(tmp_path / "c.toml", ask=lambda q: "Claude" in q)
    assert r["created"] and calls == ["claude"] and r["skipped"] == ["pi"]


def test_cli_skill(capsys):
    assert main(["--skill"]) == 0
    assert capsys.readouterr().out.startswith("---\nname: jarvis")
    assert main(["--skill", "morning"]) == 0
    assert "name: morning" in capsys.readouterr().out
    assert main(["--skill", "nope"]) == 2


def test_bundled_skills_are_prompts():
    names = {sk.name for sk in skills.load(skills.find_dir(None))}
    assert {"jarvis", "morning"} <= names


def test_cli_setup_errors_are_json(cfg, capsys):
    assert main(["--config", str(cfg), "setup", "add", "mail.g", "--type", "nope"]) == 2
    assert '"ok": false' in capsys.readouterr().out


def test_several_accounts_of_one_type(tmp_path):
    """Two Gmail and two iCloud accounts side by side, each with its own secret."""
    from jarvis import setup as s
    from jarvis.config import load
    from jarvis.core import Jarvis

    path = tmp_path / "config.toml"
    s.init(path, "America/Edmonton")
    for name, preset, user in (
        ("personal", "gmail", "a@gmail.com"),
        ("work", "gmail", "b@company.com"),
        ("icloud", "icloud", "c@icloud.com"),
        ("family", "icloud", "d@me.com"),
    ):
        s.add(path, f"mail.{name}", "imap", preset, {"user": user})
    cfg = load(path)
    specs = {p.full_name: p for p in cfg.providers if p.category == "mail"}
    assert set(specs) == {"mail.personal", "mail.work", "mail.icloud", "mail.family"}
    assert specs["mail.work"].options["host"] == "imap.gmail.com"
    assert specs["mail.family"].options["drafts"] == "Drafts"
    # `jarvis setup secret` keeps each account's password under its own name
    assert len({s._secret_ref(name, "password") for name in specs}) == 4
    j = Jarvis(cfg)
    assert {p.name for p in j._by_category("mail")} == set(specs)
