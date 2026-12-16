import asyncio
import json
import tomllib

import pytest

from jarvis import secret_entry
from jarvis import settings as st
from jarvis import setup as s
from jarvis.config import ConfigError, load
from jarvis.core import Jarvis
from jarvis.server import build


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("KB_USER", "Sam")
    monkeypatch.setattr(secret_entry, "keyring_usable", lambda: False)
    path = home / ".config" / "jarvis" / "config.toml"
    s.init(path, "America/Toronto")
    return path


def data(path):
    return tomllib.loads(path.read_text())


def test_defaults_and_questions(cfg):
    out = st.current(cfg)
    assert out["kb"]["root"] == {
        "value": "~/Documents/knowhow",
        "from": "default",
        "path": str(cfg.parents[2] / "Documents" / "knowhow"),
        "exists": False,
    }
    assert out["kb"]["vault"]["value"] == "personal"
    assert out["documents"]["areas"]["value"][0] == "Tax"
    asked = {q["setting"] for q in out["to_ask"]}
    assert asked == {"kb_root", "vault", "records", "areas", "blog"}


def test_configure_saves_and_only_changes_what_is_given(cfg, tmp_path):
    r = st.configure(cfg, kb_root=str(tmp_path / "kb"), vault="me", areas=["Tax", " Car "])
    assert r["ok"] and set(r["changed"]) == {"kb.root", "kb.vault", "documents.areas"}
    assert data(cfg)["kb"] == {"root": str(tmp_path / "kb"), "vault": "me"}
    assert data(cfg)["documents"] == {"areas": ["Tax", "Car"]}
    st.configure(cfg, records="~/Records")
    assert data(cfg)["documents"] == {"areas": ["Tax", "Car"], "root": "~/Records"}
    assert data(cfg)["kb"]["vault"] == "me"
    out = st.current(cfg)
    assert out["documents"]["root"]["from"] == "config"
    assert {q["setting"] for q in out["to_ask"]} == {"vault", "blog"}


@pytest.mark.parametrize(
    ("args", "error"),
    [
        ({"kb_root": "~/Library/Mobile Documents/com~apple~CloudDocs/kb"}, "cloud-synced"),
        ({"kb_root": "relative/kb"}, "full path"),
        ({"vault": "My Vault"}, "kebab-case"),
        ({"areas": ["  "]}, "at least one"),
        ({"areas": ["Tax/2026"]}, "slashes"),
        ({"records": "Records"}, "full path"),
    ],
)
def test_configure_refuses(cfg, args, error):
    r = st.configure(cfg, **args)
    assert not r["ok"] and error in r["error"]
    assert "kb" not in data(cfg) and "documents" not in data(cfg)


def test_bad_tables_in_config_are_reported(cfg):
    cfg.write_text(cfg.read_text() + '\n[kb]\ncolour = "red"\n[documents]\nareas = []\n')
    with pytest.raises(ConfigError) as err:
        load(cfg)
    assert any("unknown key 'colour'" in p for p in err.value.problems)
    assert any("list of names" in p for p in err.value.problems)


def test_configure_adds_a_blog_and_asks_for_login(cfg):
    r = st.configure(cfg, blog="mine")
    assert r["blog"]["destination"] == "publish.blog" and r["blog"]["status"] == "added"
    assert "jarvis setup login publish.blog" in r["blog"]["tell_user"]
    assert data(cfg)["publish"]["blog"]["collection"] == "mine"
    blogs = r["settings"]["blogs"]
    assert blogs[0]["blog"] == "mine" and blogs[0]["logged_in"] is False
    assert any(q["setting"] == "login" for q in r["settings"]["to_ask"])
    r = st.configure(cfg, blog="other", blog_url="https://blog.example.com")
    assert r["blog"]["status"] == "updated"
    assert data(cfg)["publish"]["blog"]["blog_url"] == "https://blog.example.com"


def test_create_vault_with_bundled_tooling(cfg, tmp_path):
    kb = tmp_path / "kb"
    r = st.configure(cfg, kb_root=str(kb), vault="personal", create_vault=True)
    assert r["ok"], r["vault"]["output"]
    assert (kb / "personal" / "CLAUDE.md").is_file()
    assert (kb / "personal" / "templates" / "journal.md").is_file()
    assert (kb / "CLAUDE.md").is_symlink()
    assert r["settings"]["kb"]["vault"]["exists"] is True
    assert r["settings"]["kb"]["vaults"] == ["personal"]


def test_tools_through_mcp(cfg):
    srv = build(Jarvis(load(cfg)))
    out = asyncio.run(srv.call_tool("configure", {"vault": "notes", "areas": ["Tax"]}))
    assert not out.is_error and out.structured_content["changed"] == [
        "kb.vault",
        "documents.areas",
    ]
    out = asyncio.run(srv.call_tool("settings", {}))
    assert out.structured_content["kb"]["vault"]["value"] == "notes"
    with pytest.raises(Exception, match="kebab-case"):
        asyncio.run(srv.call_tool("configure", {"vault": "Bad Name"}))


def test_status_includes_settings(cfg):
    out = s.status(cfg)
    assert out["settings"]["kb"]["vault"]["value"] == "personal"
    assert out["to_ask"] and any("configure" in n for n in out["next"])
    json.dumps(out)


def test_moving_the_kb_updates_pointer_and_router(cfg, tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    assert st.configure(cfg, kb_root=str(old), create_vault=True)["ok"]
    claude_md = cfg.parents[2] / ".claude" / "CLAUDE.md"
    claude_md.write_text(claude_md.read_text() + f"- mine\n\n## Notes\nold copy at {old}\n")
    new.mkdir()
    (new / "CLAUDE.md").symlink_to(tmp_path / "gone" / "jarvis" / "_kb/templates/root/CLAUDE.md")
    r = st.configure(cfg, kb_root=str(new), create_vault=True)
    assert r["ok"], r["vault"]["output"]
    text = claude_md.read_text()
    pointer, _, rest = text.partition("## Notes")
    assert str(new) in pointer and str(old) not in pointer and "- mine" in pointer
    assert rest == f"\nold copy at {old}\n"  # outside the pointer block: untouched
    assert (new / "CLAUDE.md").resolve() == (st.kb_tooling() / "templates/root/CLAUDE.md").resolve()
    assert list(claude_md.parent.glob("CLAUDE.md.bak-*"))
