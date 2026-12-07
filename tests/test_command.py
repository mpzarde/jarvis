import json
import sys

from conftest import BASE, make_config
from jarvis.core import Jarvis

SCRIPT = (
    "import json, os; print(json.dumps([{'id': 'h1', 'title': 'Finish report', "
    "'due': '2026-12-06', 'owner': 'agent', 'since': os.environ['JARVIS_SINCE'][:4]}]))"
)


def config(tmp_path, command, extra=""):
    entry = f'\n[todo.handoff]\ntype = "command"\ncommand = {json.dumps(command)}\n{extra}'
    return Jarvis(make_config(tmp_path, BASE + entry))


def test_items_from_command(tmp_path):
    jarvis = config(tmp_path, [sys.executable, "-c", SCRIPT], "meta = { delegable = true }\n")
    items = [i for i in jarvis.gather()["items"] if i["category"] == "todo"]
    assert items == [
        {
            "category": "todo",
            "provider": "todo.handoff",
            "id": "h1",
            "title": "Finish report",
            "due": "2026-12-06",
            "meta": {"delegable": True, "owner": "agent", "since": items[0]["meta"]["since"]},
        }
    ]


def test_read_falls_back_to_list(tmp_path):
    jarvis = config(tmp_path, [sys.executable, "-c", SCRIPT])
    assert jarvis.read("todo.handoff", "h1")["title"] == "Finish report"


def test_bad_output_is_an_error_not_a_crash(tmp_path):
    jarvis = config(tmp_path, [sys.executable, "-c", "print('not json')"])
    errors = jarvis.gather()["errors"]
    assert errors[0]["provider"] == "todo.handoff" and "not JSON" in errors[0]["error"]


def test_failing_command_reports_stderr(tmp_path):
    jarvis = config(tmp_path, [sys.executable, "-c", "import sys; sys.exit('nope')"])
    assert "nope" in jarvis.gather()["errors"][0]["error"]


def test_missing_command(tmp_path):
    jarvis = config(tmp_path, ["definitely-not-a-real-command-xyz"])
    assert "not found" in jarvis.gather()["errors"][0]["error"]
