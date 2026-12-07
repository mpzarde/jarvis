import io
import json

import pytest

from conftest import BASE
from jarvis.cli import main, parse_call_args
from jarvis.setup import types


def test_parse_call_args(tmp_path):
    prefs = tmp_path / "prefs.md"
    prefs.write_text("It's Sam's \"list\"\n")
    args = parse_call_args(
        ["key=morning/preferences", f"text=@{prefs}", "limit:=5", 'sources:=["mail"]', "x=a:=b"]
    )
    assert args == {
        "key": "morning/preferences",
        "text": "It's Sam's \"list\"\n",
        "limit": 5,
        "sources": ["mail"],
        "x": "a:=b",
    }
    assert parse_call_args(['{"a": 1}', "b=2"]) == {"a": 1, "b": "2"}
    # the shell ate the quotes: categories:=\["mail"\] arrives as [mail]
    assert parse_call_args(["categories:=[mail, calendar]"]) == {"categories": ["mail", "calendar"]}
    assert parse_call_args(["-"], io.StringIO('{"workflow": "morning"}')) == {"workflow": "morning"}


@pytest.mark.parametrize("bad", ["novalue", ":=1", "-x"])
def test_parse_call_args_rejects(bad):
    with pytest.raises(ValueError):
        parse_call_args([bad] if bad != ":=1" else ["k:=not json"])


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(BASE.replace("{tmp}", str(tmp_path)))
    return path


def run(capsys, *argv):
    code = main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def test_call_errors_are_json_on_stdout(config, capsys):
    code, out = run(capsys, "--config", str(config), "call", "store_put", "key=x", "body=oops")
    assert code == 1 and out["ok"] is False and "text" in out["error"]
    code, out = run(
        capsys,
        "--config",
        str(config),
        "call",
        "act",
        "provider=mail.home",
        "action=archive",
        'ids:=["1"]',
    )
    assert code == 1 and "nothing was changed" in out["error"]


def test_call_with_file_argument(config, tmp_path, capsys):
    note = tmp_path / "n.md"
    note.write_text("apostrophes don't break anything\n")
    code, out = run(
        capsys, "--config", str(config), "call", "store_put", "key=notes/a", f"text=@{note}"
    )
    assert code == 0 and out["changed"] is True
    code, out = run(capsys, "--config", str(config), "call", "store_get", "key=notes/a")
    assert out["text"] == "apostrophes don't break anything\n"


def test_types_documents_item_format():
    fmt = types("todo")["item_format"]
    assert "id" in fmt["fields"] and "JARVIS_SINCE" in fmt["command_output"]
