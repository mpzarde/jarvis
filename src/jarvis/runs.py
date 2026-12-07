"""`jarvis run <workflow>`: one unattended run, as a scheduled job starts it.

1. Take a lock, so a slow run and the next one never overlap.
2. With `only_if_new`, gather first (no model involved) and stop if nothing new
   arrived since the last successful run. A check every 15 minutes then costs
   almost nothing when the inbox is quiet.
3. Start the workflow's agent headless with a short prompt naming the skill.
4. Record the result. `gather` tells the agent about the run (scheduled time,
   which items are new) through the workflow context.

State lives in <state_dir>/runs/: <workflow>.json (last success, seen ids, the run
in progress) and history.jsonl. Output goes to <state_dir>/logs/<workflow>.log.
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from . import agents
from .config import Config, WorkflowSpec

MAX_SEEN = 2000
MAX_NEW_IN_CONTEXT = 200
CURRENT_FRESH = timedelta(hours=3)


class RunError(Exception):
    pass


# ----- state -------------------------------------------------------------------


def runs_dir(state_dir: Path) -> Path:
    return state_dir / "runs"


def load_state(state_dir: Path, workflow: str) -> dict[str, Any]:
    path = runs_dir(state_dir) / f"{workflow}.json"
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state_dir: Path, workflow: str, state: dict[str, Any]) -> None:
    folder = runs_dir(state_dir)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f".{workflow}.json.tmp"
    tmp.write_text(json.dumps(state, indent=2))
    os.replace(tmp, folder / f"{workflow}.json")


def last_success(state_dir: Path, workflow: str) -> str | None:
    """When the last successful run started (ISO), for `since = "last"`."""
    return load_state(state_dir, workflow).get("last_success")


def current_run(state_dir: Path, workflow: str, now: datetime) -> dict[str, Any] | None:
    """The run in progress, for the agent's workflow context."""
    current = load_state(state_dir, workflow).get("current")
    if not current:
        return None
    try:
        started = datetime.fromisoformat(current["started"])
    except (KeyError, ValueError):
        return None
    return current if now - started < CURRENT_FRESH else None


def _history(state_dir: Path, record: dict[str, Any]) -> None:
    folder = runs_dir(state_dir)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "history.jsonl").open("a") as fh:
        fh.write(json.dumps(record) + "\n")


@contextmanager
def _lock(state_dir: Path, workflow: str):
    folder = runs_dir(state_dir)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f"{workflow}.lock").open("w") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


# ----- the run -------------------------------------------------------------------


def prompt(spec: WorkflowSpec, slot: str | None) -> str:
    when = f" (the {slot} run)" if slot else ""
    return (
        f"Run the {spec.name} workflow with Jarvis now, following the `{spec.skill}` skill. "
        f"This is an unattended scheduled run{when}: nobody is watching, so don't ask "
        f"questions; do the run and finish. Start with Jarvis's gather tool, "
        f'workflow "{spec.name}".'
    )


AgentRunner = Callable[[list[str], Path, float], int]


def _run_agent(argv: list[str], log: Path, timeout: float) -> int:
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as out:
        try:
            return subprocess.run(
                argv,
                # The agent's Jarvis server inherits this and never sends replies.
                env={**os.environ, "JARVIS_UNATTENDED": "1"},
                stdout=out,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                cwd=Path.home(),
                timeout=timeout,
                check=False,
            ).returncode
        except subprocess.TimeoutExpired:
            out.write(f"\n[jarvis] timed out after {timeout:.0f}s\n")
            return 124
        except OSError as exc:
            out.write(f"\n[jarvis] could not start the agent: {exc}\n")
            return 127


def run(
    config: Config,
    workflow: str,
    *,
    force: bool = False,
    dry_run: bool = False,
    run_agent: AgentRunner = _run_agent,
    now: datetime | None = None,
) -> dict[str, Any]:
    from .core import Jarvis  # core imports this module

    spec = config.workflows.get(workflow)
    if spec is None:
        raise RunError(f"no [workflow.{workflow}] (set it up first: jarvis setup workflow)")
    if not spec.agent:
        raise RunError(
            f"[workflow.{workflow}] has no agent to run it "
            f"(jarvis setup schedule {workflow} --agent pi|claude|codex)"
        )
    jarvis = Jarvis(config)
    now = now or jarvis.ctx.now()
    state_dir = config.state_dir
    slot_time = spec.schedule.slot(now) if spec.schedule else None
    slot = slot_time.strftime("%H:%M") if slot_time else None
    argv = agents.headless_command(spec.agent, prompt(spec, slot), spec.model)
    record: dict[str, Any] = {"workflow": workflow, "started": now.isoformat(), "slot": slot}

    with _lock(state_dir, workflow) as locked:
        if not locked:
            record.update(ran=False, reason="the previous run is still going")
            _history(state_dir, record)
            return record

        state = load_state(state_dir, workflow)
        ids: list[str] | None = None
        new: list[str] = []
        if spec.only_if_new:
            gathered = jarvis.gather(workflow=workflow)
            ids = [f"{i['provider']}:{i['id']}" for i in gathered["items"]]
            seen = set(state.get("seen", []))
            new = [i for i in ids if i not in seen]
            record["new"] = len(new)
            if gathered["errors"]:
                record["errors"] = gathered["errors"]
            if not new and not force:
                record.update(ran=False, reason="nothing new")
                if not dry_run:
                    _history(state_dir, record)
                return record

        if dry_run:
            record.update(ran=False, reason="dry run", command=argv)
            return record

        state["current"] = {
            "started": now.isoformat(),
            "slot": slot,
            "unattended": True,
            **({"new": new[:MAX_NEW_IN_CONTEXT]} if spec.only_if_new else {}),
        }
        save_state(state_dir, workflow, state)
        log = state_dir / "logs" / f"{workflow}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a") as out:
            out.write(f"\n===== {now.isoformat()} {workflow} slot={slot} =====\n")
        code = run_agent(argv, log, spec.timeout)

        state = load_state(state_dir, workflow)
        state.pop("current", None)
        if code == 0:
            state["last_success"] = now.isoformat()
            if ids is not None:
                state["seen"] = ids[-MAX_SEEN:]
        save_state(state_dir, workflow, state)
        record.update(ran=True, ok=code == 0, exit=code, log=str(log))
        _history(state_dir, record)
        return record


def recent(state_dir: Path, workflow: str, limit: int = 5) -> list[dict[str, Any]]:
    """The last few runs of a workflow, newest first, for `jarvis setup status`."""
    path = runs_dir(state_dir) / "history.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("workflow") == workflow:
            rows.append(row)
    return rows[-limit:][::-1]
