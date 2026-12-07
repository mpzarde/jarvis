import json

import pytest

from conftest import BASE, make_config
from jarvis.core import Jarvis, JarvisError

# The exact shape an agent wrote on a real machine before this provider existed.
EXISTING = [
    {
        "id": "reply-to-accountant",
        "title": "Reply to the accountant about the tax forms",
        "due": "2026-12-06",
        "review": False,
        "created": "2026-12-06",
        "source": "mail:1000.42",
    }
]


def jarvis_with(tmp_path, filename, mode="suggest"):
    path = tmp_path / filename
    text = BASE.replace('"suggest"', f'"{mode}"')
    text += f'\n[todo.list]\ntype = "todofile"\npath = "{path}"\n'
    return Jarvis(make_config(tmp_path, text)), path


def todos(j):
    return [i for i in j.gather(categories=["todo"], until="30d")["items"]]


def test_reads_existing_json_file(tmp_path):
    j, path = jarvis_with(tmp_path, "todos.json")
    path.write_text(json.dumps(EXISTING))
    [item] = todos(j)
    assert item["id"] == "reply-to-accountant" and item["due"] == "2026-12-06"
    assert item["meta"]["source"] == "mail:1000.42"
    assert item["actions"] == ["complete"]


def test_window_keeps_undated_and_due_items_only(tmp_path):
    j, path = jarvis_with(tmp_path, "todos.json")
    path.write_text(
        json.dumps(
            [
                {"title": "someday"},
                {"title": "far future", "due": "2099-01-01"},
                {"title": "done one", "done": True},
            ]
        )
    )
    assert [i["title"] for i in todos(j)] == ["someday"]


def test_add_json_creates_file_and_dedupes(tmp_path):
    j, path = jarvis_with(tmp_path, "todos.json")
    r = j.add_todo("Call the bank", due="2026-12-09", notes="re: card", source="mail.g:1.2")
    assert r["created"] is True and r["provider"] == "todo.list"
    again = j.add_todo("Something else worded differently", source="mail.g:1.2")
    assert again["created"] is False  # same source
    same_title = j.add_todo("call  the BANK")
    assert same_title["created"] is False
    data = json.loads(path.read_text())
    assert len(data) == 1 and data[0]["notes"] == "re: card" and data[0]["done"] is False


def test_add_allowed_in_suggest_mode_and_logged(tmp_path):
    j, _ = jarvis_with(tmp_path, "todos.json")
    j.add_todo("Renew passport")
    log = (tmp_path / "state" / "actions.jsonl").read_text()
    assert '"op": "add_todo"' in log


def test_add_rejects_bad_due(tmp_path):
    j, _ = jarvis_with(tmp_path, "todos.json")
    with pytest.raises(JarvisError, match="ISO date"):
        j.add_todo("x", due="next tuesday")


def test_complete_marks_done_keeps_task_and_backup(tmp_path):
    j, path = jarvis_with(tmp_path, "todos.json", mode="act")
    path.write_text(json.dumps(EXISTING))
    result = j.act("todo.list", "complete", ["reply-to-accountant", "nope"])
    assert [r["ok"] for r in result["results"]] == [True, False]
    data = json.loads(path.read_text())
    assert data[0]["done"] is True and data[0]["review"] is False  # other fields kept
    assert json.loads((tmp_path / "todos.json.bak").read_text()) == EXISTING
    assert todos(j) == []


def test_complete_needs_act_mode(tmp_path):
    j, path = jarvis_with(tmp_path, "todos.json")
    path.write_text(json.dumps(EXISTING))
    with pytest.raises(JarvisError, match="nothing was changed"):
        j.act("todo.list", "complete", ["reply-to-accountant"])


def test_markdown_roundtrip(tmp_path):
    j, path = jarvis_with(tmp_path, "todo.md", mode="act")
    path.write_text(
        "# My list\n- [ ] Book dentist due:2026-12-09 !high\n- [x] Pay hydro\nnotes here\n"
    )
    [item] = todos(j)
    assert item["title"] == "Book dentist" and item["due"] == "2026-12-09"
    assert item["meta"]["priority"] == "high"
    j.add_todo("Buy milk", due="2026-12-07")
    assert j.add_todo("buy milk")["created"] is False
    j.act("todo.list", "complete", [item["id"]])
    text = path.read_text()
    assert "- [x] Book dentist due:2026-12-09 !high" in text
    assert "- [ ] Buy milk due:2026-12-07" in text
    assert text.startswith("# My list") and "notes here" in text


def test_obsidian_due_date(tmp_path):
    j, path = jarvis_with(tmp_path, "todo.md")
    path.write_text("- [ ] File taxes 📅 2026-12-01\n")
    assert todos(j)[0]["due"] == "2026-12-01"


def test_no_creator_configured(jarvis):
    with pytest.raises(JarvisError, match="no to-do list"):
        jarvis.add_todo("x")


def test_invalid_json_is_a_clear_error(tmp_path):
    j, path = jarvis_with(tmp_path, "todos.json")
    path.write_text("{oops")
    assert "not valid JSON" in j.gather(categories=["todo"])["errors"][0]["error"]
