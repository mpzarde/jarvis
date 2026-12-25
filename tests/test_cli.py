import io
import json

import pytest

from conftest import BASE
from jarvis.cli import main, parse_call_args


def test_parse_call_args(tmp_path):
    post = tmp_path / "post.md"
    post.write_text("It's Sam's \"list\"\n")
    args = parse_call_args(
        ["title=Hello", f"body=@{post}", "limit:=5", 'tags:=["a"]', "x=a:=b", "draft:=true"]
    )
    assert args == {
        "title": "Hello",
        "body": "It's Sam's \"list\"\n",
        "limit": 5,
        "tags": ["a"],
        "x": "a:=b",
        "draft": True,
    }
    assert parse_call_args(['{"a": 1}', "b=2"]) == {"a": 1, "b": "2"}
    # the shell ate the quotes: tags:=\["a"\] arrives as [a]
    assert parse_call_args(["tags:=[a, b]"]) == {"tags": ["a", "b"]}
    assert parse_call_args(["-"], io.StringIO('{"title": "T"}')) == {"title": "T"}


@pytest.mark.parametrize("bad", ["novalue", "k:=not json"])
def test_parse_call_args_rejects(bad):
    with pytest.raises(ValueError):
        parse_call_args([bad])


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(BASE.replace("{tmp}", str(tmp_path)))
    return path


def run(capsys, *argv):
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_providers_prints_config_and_rows(config, capsys):
    assert main(["--config", str(config), "providers", "--no-check"]) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"config: {config}\n")
    assert "publish.blog" in out and "fake-blog" in out


def test_call_publish_with_file_argument(config, tmp_path, capsys):
    post = tmp_path / "p.md"
    post.write_text("apostrophes don't break anything\n")
    code, out = run(
        capsys,
        "--config",
        str(config),
        "call",
        "publish",
        "destination=publish.blog",
        "title=T",
        f"body=@{post}",
    )
    assert code == 0 and out["url"] == "https://blog.example/1"


def test_call_errors_are_json_on_stdout(config, capsys):
    code, out = run(
        capsys, "--config", str(config), "call", "publish", "destination=x", "title=T", "body=B"
    )
    assert code == 1 and out["ok"] is False and "unknown destination" in out["error"]


def test_cli_skill(capsys):
    assert main(["--skill"]) == 0
    assert capsys.readouterr().out.startswith("---\nname: jarvis")
    assert main(["--skill", "projects"]) == 0
    assert "name: projects" in capsys.readouterr().out
    assert main(["--skill", "nope"]) == 2


def test_retired_commands_are_gone(capsys):
    for argv in (["run", "morning"], ["setup", "schedule", "morning"]):
        with pytest.raises(SystemExit):
            main(argv)


def test_connect_claude_connects_every_claude_app_and_offers_the_zip(
    tmp_path, monkeypatch, capsys
):
    from jarvis import agents, package

    connected = []
    monkeypatch.setattr(agents, "expand", lambda names: ["claude", "claude-desktop"])
    monkeypatch.setattr(
        agents,
        "connect",
        lambda name, force=False: connected.append(name)
        or {"agent": name, "label": name, "ok": True},
    )
    monkeypatch.setattr(package, "default_out_dir", lambda: tmp_path)
    assert main(["connect", "claude"]) == 0
    assert connected == ["claude", "claude-desktop"]
    out = capsys.readouterr().out
    assert f"Plugin zip: {tmp_path}" in out and "Upload plugin" in out


def test_connect_pi_offers_no_zip(monkeypatch, capsys):
    from jarvis import agents

    monkeypatch.setattr(agents, "expand", lambda names: ["pi"])
    monkeypatch.setattr(
        agents, "connect", lambda name, force=False: {"agent": name, "label": name, "ok": True}
    )
    assert main(["connect", "pi"]) == 0
    assert "Plugin zip" not in capsys.readouterr().out


def test_serve_starts_a_config_on_a_new_machine(tmp_path, monkeypatch):
    from jarvis import server

    ran = []
    monkeypatch.setattr(server, "build", lambda jarvis: type("S", (), {"run": ran.append})())
    path = tmp_path / "jarvis" / "config.toml"
    assert main(["--config", str(path), "serve"]) == 0
    assert path.exists() and ran == ["stdio"]


def test_kb_import_runs_the_script_on_the_configured_kb(tmp_path, monkeypatch):
    import subprocess

    calls = []
    monkeypatch.setattr(
        subprocess, "run", lambda argv, env, check: calls.append((argv, env)) or type("P", (), {"returncode": 0})()
    )
    path = tmp_path / "config.toml"
    path.write_text(f'[kb]\nroot = "{tmp_path / "kb"}"\n')
    assert main(["--config", str(path), "kb", "import", "scan", "/notes"]) == 0
    argv, env = calls[0]
    assert argv[1].endswith("bin/kb-import.sh") and argv[2:] == ["scan", "/notes"]
    assert env["KB_ROOT"] == str(tmp_path / "kb")
