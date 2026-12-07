import json
import subprocess
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from conftest import BASE, make_config
from jarvis import runs, setup
from jarvis.core import Jarvis

TZ = ZoneInfo("America/Toronto")
CHECK = """
[workflow.mail-check]
sources = ["mail"]
since = "last"
agent = "pi"
only_if_new = true
schedule = { at = ["10:00", "14:00"] }
"""


@pytest.fixture
def cfg(tmp_path):
    return make_config(tmp_path, BASE + CHECK)


class Agent:
    """Stands in for the agent process; can look at the context gather gives it."""

    def __init__(self, cfg, code=0):
        self.cfg, self.code, self.calls, self.context = cfg, code, [], None

    def __call__(self, argv, log, timeout):
        self.calls.append(argv)
        self.context = Jarvis(self.cfg).gather(workflow="mail-check")["workflow"]
        return self.code


def test_run_starts_agent_with_prompt_and_records(cfg):
    agent = Agent(cfg)
    now = datetime(2026, 12, 7, 14, 2, tzinfo=TZ)
    result = runs.run(cfg, "mail-check", run_agent=agent, now=now)
    assert result["ran"] and result["ok"] and result["slot"] == "14:00" and result["new"] == 2
    argv = agent.calls[0]
    assert argv[0].endswith("pi") and argv[1] == "-p" and "mail-check" in argv[2]
    assert "unattended" in argv[2] and "14:00" in argv[2]
    run_ctx = agent.context["run"]  # the agent sees the run through gather
    assert run_ctx["slot"] == "14:00" and sorted(run_ctx["new"]) == ["mail.home:1", "mail.home:2"]
    state = runs.load_state(cfg.state_dir, "mail-check")
    assert "current" not in state and state["last_success"] == now.isoformat()
    assert runs.recent(cfg.state_dir, "mail-check")[0]["ok"] is True


def test_nothing_new_skips_agent(cfg):
    agent = Agent(cfg)
    runs.run(cfg, "mail-check", run_agent=agent, now=datetime(2026, 12, 7, 10, tzinfo=TZ))
    second = runs.run(cfg, "mail-check", run_agent=agent, now=datetime(2026, 12, 7, 14, tzinfo=TZ))
    assert second == {**second, "ran": False, "reason": "nothing new"}
    assert len(agent.calls) == 1
    forced = runs.run(
        cfg, "mail-check", run_agent=agent, force=True, now=datetime(2026, 12, 7, 14, tzinfo=TZ)
    )
    assert forced["ran"] and len(agent.calls) == 2


def test_failed_run_keeps_items_new(cfg):
    runs.run(
        cfg, "mail-check", run_agent=Agent(cfg, code=1), now=datetime(2026, 12, 7, 10, tzinfo=TZ)
    )
    state = runs.load_state(cfg.state_dir, "mail-check")
    assert "last_success" not in state and "seen" not in state
    again = runs.run(
        cfg, "mail-check", run_agent=Agent(cfg), now=datetime(2026, 12, 7, 10, 15, tzinfo=TZ)
    )
    assert again["ran"] and again["new"] == 2


def test_dry_run_changes_nothing(cfg):
    result = runs.run(cfg, "mail-check", dry_run=True, run_agent=Agent(cfg))
    assert result["reason"] == "dry run" and result["command"][1] == "-p"
    assert runs.load_state(cfg.state_dir, "mail-check") == {}


def test_overlapping_run_is_skipped(cfg):
    inner = {}

    def agent(argv, log, timeout):
        inner.update(runs.run(cfg, "mail-check", run_agent=agent, force=True))
        return 0

    runs.run(cfg, "mail-check", run_agent=agent, force=True)
    assert inner["reason"] == "the previous run is still going"


def test_since_last_uses_last_success(cfg):
    j = Jarvis(cfg)
    assert j.gather(workflow="mail-check")["window"]["since"]  # falls back to 24h
    earlier = datetime.now(TZ).replace(microsecond=0) - timedelta(hours=1)
    runs.save_state(cfg.state_dir, "mail-check", {"last_success": earlier.isoformat()})
    assert j.gather(workflow="mail-check")["window"]["since"] == earlier.isoformat()
    future = earlier + timedelta(days=2)  # clock went back: fall back to 24h
    runs.save_state(cfg.state_dir, "mail-check", {"last_success": future.isoformat()})
    assert j.gather(workflow="mail-check")["window"]["since"] < earlier.isoformat()


def test_run_needs_an_agent(tmp_path):
    cfg = make_config(tmp_path, BASE + '\n[workflow.morning]\nsources = ["mail"]\n')
    with pytest.raises(runs.RunError, match="no agent"):
        runs.run(cfg, "morning")


def test_context_has_shared_preferences_and_other_workflows(tmp_path):
    cfg = make_config(
        tmp_path, BASE + CHECK + '\n[workflow.morning]\nsources = ["mail", "calendar"]\n'
    )
    j = Jarvis(cfg)
    j.store_put("mail/preferences", "Archive sales mail.")
    j.store_put("mail-check/latest", "Flagged the bank at 14:00.")
    context = j.gather(workflow="morning")["workflow"]
    assert context["shared_preferences"] == {"mail": "Archive sales mail."}
    assert context["other_workflows"] == {"mail-check": "Flagged the bank at 14:00."}
    assert "schedule" not in context
    assert j.gather(workflow="mail-check")["workflow"]["schedule"] == "daily at 10:00, 14:00"


# ----- setup schedule ----------------------------------------------------------------


class FakeRunner:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, stdin=None):
        self.calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")


def test_setup_schedule_saves_and_installs(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text(
        (BASE + '\n[workflow.mail-check]\nsources = ["mail"]\n').replace("{tmp}", str(tmp_path))
    )
    run = FakeRunner()
    result = setup.schedule(
        path,
        "mail-check",
        every="15m",
        between="07:00-22:00",
        days="weekdays",
        agent="pi",
        only_if_new=True,
        kind="systemd",
        home=tmp_path,
        run=run,
    )
    assert result["schedule"] == "weekdays, every 15m from 07:00 to 22:00"
    assert result["backend"] == "systemd" and result["agent"] == "pi"
    timer = (tmp_path / ".config/systemd/user/jarvis-mail-check.timer").read_text()
    assert "America/Toronto" in timer
    service = (tmp_path / ".config/systemd/user/jarvis-mail-check.service").read_text()
    assert f"--config {path}" in service and "run mail-check" in service
    text = path.read_text()
    assert 'schedule = {every = "15m"' in text and "only_if_new = true" in text

    # change only the days; the times stay
    result = setup.schedule(
        path, "mail-check", days="daily", kind="systemd", home=tmp_path, run=run
    )
    assert result["schedule"] == "daily, every 15m from 07:00 to 22:00"

    off = setup.schedule(path, "mail-check", off=True, kind="systemd", home=tmp_path, run=run)
    assert off["schedule"] is None and "schedule =" not in path.read_text()
    assert not (tmp_path / ".config/systemd/user/jarvis-mail-check.timer").exists()


def test_setup_schedule_errors(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text(
        (BASE + '\n[workflow.morning]\nsources = ["mail"]\n').replace("{tmp}", str(tmp_path))
    )
    with pytest.raises(setup.SetupError, match="set the workflow up first"):
        setup.schedule(path, "nope", every="15m", install=False)
    with pytest.raises(setup.SetupError, match="divide an hour"):
        setup.schedule(path, "morning", every="7m", agent="pi", install=False)
    with pytest.raises(setup.SetupError, match="--every"):
        setup.schedule(path, "morning", agent="pi", install=False)
    monkeypatch.setattr("jarvis.agents.detect", lambda: [])
    with pytest.raises(setup.SetupError, match="which agent"):
        setup.schedule(path, "morning", at="10:00", install=False)
    assert json.dumps(setup.schedule(path, "morning", at="7:30am", agent="claude", install=False))
