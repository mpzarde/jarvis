import json

import pytest

from conftest import ACTED, BASE, SENT, make_config
from jarvis.core import Jarvis, JarvisError


def test_gather_merges_categories_sorted_by_time(jarvis):
    result = jarvis.gather()
    assert [i["title"] for i in result["items"]] == ["Newsletter", "Invoice due", "Dentist"]
    assert {i["category"] for i in result["items"]} == {"mail", "calendar"}
    assert result["errors"] == []
    assert result["mode"] == "suggest"


def test_gather_filters_categories(jarvis):
    result = jarvis.gather(categories=["calendar"])
    assert [i["id"] for i in result["items"]] == ["e1"]


def test_gather_rejects_non_input_category(jarvis):
    with pytest.raises(JarvisError):
        jarvis.gather(categories=["store"])


def test_one_failing_provider_does_not_stop_gather(tmp_path):
    cfg = make_config(tmp_path, BASE + '\n[mail.broken]\ntype = "fake-mail"\nfail = true\n')
    result = Jarvis(cfg).gather()
    assert result["errors"] == [{"provider": "mail.broken", "error": "boom"}]
    assert len(result["items"]) == 3


def test_unknown_type_is_reported_not_fatal(tmp_path):
    cfg = make_config(tmp_path, BASE + '\n[todo.x]\ntype = "nope"\n')
    jarvis = Jarvis(cfg)
    assert any(e["provider"] == "todo.x" for e in jarvis.gather()["errors"])
    row = next(r for r in jarvis.providers(check=False) if r["name"] == "todo.x")
    assert row["status"] == "broken"


def test_type_must_serve_category(tmp_path):
    cfg = make_config(tmp_path, BASE + '\n[todo.x]\ntype = "fake-cal"\n')
    row = next(r for r in Jarvis(cfg).providers(check=False) if r["name"] == "todo.x")
    assert "not todo" in row["error"]


def test_act_refused_in_suggest_mode(jarvis):
    with pytest.raises(JarvisError, match="nothing was changed.*Would have junked"):
        jarvis.act("mail.home", "junk", ["1"])
    assert ACTED == []


def test_act_in_act_mode_runs_and_logs(tmp_path):
    jarvis = Jarvis(make_config(tmp_path, BASE.replace('"suggest"', '"act"')))
    result = jarvis.act("mail.home", "junk", ["2"])
    assert result["results"] == [{"id": "2", "ok": True}]
    log = [
        json.loads(line) for line in (tmp_path / "state" / "actions.jsonl").read_text().splitlines()
    ]
    assert log[0]["op"] == "act" and log[0]["action"] == "junk"


def test_env_overrides_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_MODE", "act")
    assert Jarvis(make_config(tmp_path, BASE)).config.mode == "act"


def test_act_rejects_unsupported_action(tmp_path):
    jarvis = Jarvis(make_config(tmp_path, BASE.replace('"suggest"', '"act"')))
    with pytest.raises(JarvisError, match="supports"):
        jarvis.act("mail.home", "delete", ["1"])


def test_act_on_unknown_provider(jarvis):
    with pytest.raises(JarvisError, match="unknown or disabled"):
        jarvis.act("mail.nope", "archive", ["1"])


def test_deliver_sends_to_named_destination_and_files(jarvis, tmp_path):
    result = jarvis.deliver("morning", "Morning brief", "## Today\n- dentist")
    assert result["sent"][0]["ok"] is True
    assert SENT == [
        {"to": "me@example.com", "subject": "Morning brief", "body": "## Today\n- dentist"}
    ]
    latest = jarvis.store_get("morning/latest")
    assert latest["found"] and "dentist" in latest["text"]


def test_deliver_unknown_name(jarvis):
    with pytest.raises(JarvisError, match="unknown delivery"):
        jarvis.deliver("evening", "x", "y")


def test_deliver_unknown_destination_fails_that_target_only(tmp_path):
    cfg = make_config(tmp_path, BASE.replace('"mail.home:me"', '"mail.home:boss"'))
    result = Jarvis(cfg).deliver("morning", "s", "body")
    assert result["sent"][0]["ok"] is False and "unknown destination" in result["sent"][0]["error"]
    assert SENT == []
    assert result["filed"][0]["ok"] is True


def test_read_wraps_detail(jarvis):
    detail = jarvis.read("mail.home", "1")
    assert detail["text"] == "body of 1" and "note" in detail


def test_store_roundtrip_and_search(jarvis):
    jarvis.store_put("notes/plan", "call the bank\n")
    assert jarvis.store_search("BANK")["matches"][0]["key"] == "notes/plan"


WORKFLOW = """
[workflow.morning]
sources = ["calendar"]
since = "48h"
deliver = "morning"
"""


def test_gather_with_workflow_applies_sources_and_context(tmp_path):
    jarvis = Jarvis(make_config(tmp_path, BASE + WORKFLOW))
    jarvis.store_put("morning/preferences", "Boss is always important")
    jarvis.store_put("morning/latest", "# yesterday\n- call bank")
    result = jarvis.gather(workflow="morning")
    assert [i["category"] for i in result["items"]] == ["calendar"]
    wf = result["workflow"]
    assert wf["configured"] and wf["sources"] == ["calendar"] and wf["deliver"] == "morning"
    assert wf["preferences"] == "Boss is always important"
    assert "call bank" in wf["previous"]


def test_gather_with_unconfigured_workflow_hints_setup(jarvis):
    wf = jarvis.gather(workflow="morning")["workflow"]
    assert wf["configured"] is False and "jarvis setup workflow" in wf["hint"]


def test_workflow_sources_can_name_instances(tmp_path):
    cfg = BASE + '\n[workflow.morning]\nsources = ["mail.home"]\n'
    items = Jarvis(make_config(tmp_path, cfg)).gather(workflow="morning")["items"]
    assert {i["provider"] for i in items} == {"mail.home"}


def test_provider_checks_run_in_parallel_with_timeout(tmp_path):
    import time as _time

    from conftest import FakeCalendar

    def slow_check(self):
        _time.sleep(2)
        return "ok"

    text = BASE.replace(
        'state_dir = "{tmp}/state"', 'state_dir = "{tmp}/state"\ngather_timeout = 0.3'
    )
    j = Jarvis(make_config(tmp_path, text))
    original = FakeCalendar.check
    FakeCalendar.check = slow_check
    try:
        start = _time.monotonic()
        rows = {r["name"]: r for r in j.providers(check=True)}
        assert _time.monotonic() - start < 1.5
    finally:
        FakeCalendar.check = original
    assert rows["calendar.personal"]["error"] == "timed out"
    assert rows["mail.home"]["status"] == "ok"
