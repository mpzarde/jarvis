"""Workflow schedules: parse them, and turn them into OS scheduler jobs.

A schedule lives in the workflow's config:

    [workflow.mail-check]
    schedule = { every = "15m", between = "07:00-22:00", days = "weekdays" }

    [workflow.morning]
    schedule = { at = ["07:30"], days = "daily" }

`every` must divide an hour (5m, 10m, 15m, 20m, 30m) or be whole hours (1h, 2h,
...), so the same times work in every scheduler. `between` limits `every` to
whole hours, end excluded: "07:00-22:00" means 07:00 to 21:45 for 15m.

The jobs only run `jarvis run <workflow>`; everything else happens there. Jarvis
itself never runs in the background. Everything here is pure, so it's tested
without touching a real scheduler; install.py does the writing.
"""

from __future__ import annotations

import plistlib
import re
import shlex
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any

DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_SETS = {
    "daily": tuple(range(7)),
    "weekdays": tuple(range(5)),
    "weekends": (5, 6),
}
KEYS = {"every", "at", "between", "days"}


class ScheduleError(ValueError):
    pass


@dataclass(frozen=True)
class Schedule:
    every_minutes: int | None = None
    at: tuple[time, ...] = ()
    between: tuple[int, int] | None = None  # whole hours, end excluded
    days: tuple[int, ...] = DAY_SETS["daily"]  # Monday = 0
    raw: dict[str, Any] = field(default_factory=dict, compare=False)

    # ----- when it fires ------------------------------------------------------

    def times(self) -> list[time]:
        """Every time of day the job fires (on its days)."""
        if self.at:
            return sorted(self.at)
        step = self.every_minutes or 60
        first, last = self.between or (0, 24)
        out, minute = [], first * 60
        while minute < last * 60:
            out.append(time(minute // 60, minute % 60))
            minute += step
        return out

    def slot(self, now: datetime, tolerance: timedelta = timedelta(minutes=30)) -> time | None:
        """The scheduled time this run belongs to, if it started near one.

        Scheduled runs start late after sleep; a manual run is far from any slot.
        """
        if now.weekday() not in self.days:
            return None
        best, best_gap = None, tolerance
        for t in self.times():
            at = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
            gap = abs(now - at)
            if gap <= best_gap:
                best, best_gap = t, gap
        return best

    def describe(self) -> str:
        days = next((k for k, v in DAY_SETS.items() if v == self.days), None) or ",".join(
            DAY_NAMES[d] for d in self.days
        )
        if self.at:
            return f"{days} at " + ", ".join(t.strftime("%H:%M") for t in sorted(self.at))
        span = _span_text(self.every_minutes or 60)
        window = (
            f" from {self.between[0]:02d}:00 to {self.between[1]:02d}:00" if self.between else ""
        )
        return f"{days}, every {span}{window}"

    # ----- scheduler formats --------------------------------------------------

    def systemd_calendar(self, tz: str | None = None) -> list[str]:
        """OnCalendar= lines for a systemd timer, in `tz` if given (else local time)."""
        days = _systemd_days(self.days)
        prefix = f"{days} " if days else ""
        suffix = f" {tz}" if tz else ""
        if self.at:
            return [
                f"{prefix}*-*-* {t.hour:02d}:{t.minute:02d}:00{suffix}" for t in sorted(self.at)
            ]
        hours = _range(self.between, "..")
        step = self.every_minutes or 60
        if step < 60:
            return [f"{prefix}*-*-* {hours}:00/{step}:00{suffix}"]
        start = self.between[0] if self.between else 0
        end = (self.between[1] - 1) if self.between else 23
        return [f"{prefix}*-*-* {start:02d}..{end:02d}/{step // 60}:00:00{suffix}"]

    def cron_lines(self, command: str) -> list[str]:
        """crontab lines (minute hour dom month dow)."""
        dow = _cron_days(self.days)
        if self.at:
            return [f"{t.minute} {t.hour} * * {dow} {command}" for t in sorted(self.at)]
        hours = _range(self.between, "-", cron=True)
        step = self.every_minutes or 60
        if step < 60:
            return [f"*/{step} {hours} * * {dow} {command}"]
        start = self.between[0] if self.between else 0
        end = (self.between[1] - 1) if self.between else 23
        return [f"0 {start}-{end}/{step // 60} * * {dow} {command}"]

    def launchd_intervals(self) -> list[dict[str, int]]:
        """StartCalendarInterval entries (launchd counts Sunday as 0)."""
        times = self.times()
        if self.days == DAY_SETS["daily"]:
            return [{"Hour": t.hour, "Minute": t.minute} for t in times]
        return [
            {"Weekday": (d + 1) % 7, "Hour": t.hour, "Minute": t.minute}
            for d in self.days
            for t in times
        ]


def _span_text(minutes: int) -> str:
    return f"{minutes // 60}h" if minutes % 60 == 0 else f"{minutes}m"


def _range(between: tuple[int, int] | None, sep: str, cron: bool = False) -> str:
    if not between:
        return "*"
    return (
        f"{between[0]}{sep}{between[1] - 1}"
        if cron
        else f"{between[0]:02d}{sep}{between[1] - 1:02d}"
    )


def _systemd_days(days: tuple[int, ...]) -> str:
    if days == DAY_SETS["daily"]:
        return ""
    names = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    return ",".join(names[d] for d in days)


def _cron_days(days: tuple[int, ...]) -> str:
    if days == DAY_SETS["daily"]:
        return "*"
    return ",".join(str((d + 1) % 7) for d in days)


# ----- parsing ---------------------------------------------------------------

_TIME = re.compile(r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$", re.I)


def parse_time(text: str) -> time:
    """'14:00', '9:30', '2pm', '2:30 PM' → time."""
    match = _TIME.match(text.strip())
    if not match:
        raise ScheduleError(f"not a time: {text!r} (use HH:MM, e.g. 14:00)")
    hour, minute, half = int(match[1]), int(match[2] or 0), (match[3] or "").lower()
    if half:
        if not 1 <= hour <= 12:
            raise ScheduleError(f"not a time: {text!r}")
        hour = hour % 12 + (12 if half == "pm" else 0)
    if hour > 23 or minute > 59:
        raise ScheduleError(f"not a time: {text!r}")
    return time(hour, minute)


def parse_every(text: str) -> int:
    match = re.fullmatch(r"\s*(\d+)\s*(m|min|h|hr)\s*", str(text), re.I)
    if not match:
        raise ScheduleError(f"every must look like 15m or 2h, got {text!r}")
    minutes = int(match[1]) * (60 if match[2].lower().startswith("h") else 1)
    if minutes < 5:
        raise ScheduleError("every must be at least 5m")
    if minutes < 60 and 60 % minutes:
        raise ScheduleError("every must divide an hour (5m, 10m, 15m, 20m, 30m) or be whole hours")
    if minutes >= 60 and (minutes % 60 or 24 % (minutes // 60)):
        raise ScheduleError("every in hours must divide a day: 1h, 2h, 3h, 4h, 6h, 8h, 12h")
    return minutes


def parse_days(value: Any) -> tuple[int, ...]:
    if value in (None, ""):
        return DAY_SETS["daily"]
    if isinstance(value, str) and value.lower() in DAY_SETS:
        return DAY_SETS[value.lower()]
    names = value.split(",") if isinstance(value, str) else list(value)
    days = set()
    for name in names:
        key = str(name).strip().lower()[:3]
        if key not in DAY_NAMES:
            raise ScheduleError(
                f"unknown day {name!r} (use daily, weekdays, weekends or mon,tue,...)"
            )
        days.add(DAY_NAMES.index(key))
    return tuple(sorted(days))


def parse_between(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"\s*(\d{1,2}):00\s*-\s*(\d{1,2}):00\s*", str(text))
    if not match:
        raise ScheduleError(f"between must be whole hours like 07:00-22:00, got {text!r}")
    start, end = int(match[1]), int(match[2])
    if not 0 <= start < end <= 24:
        raise ScheduleError(f"between must run forward within a day, got {text!r}")
    return start, end


def parse(raw: Any) -> Schedule:
    """Validate a schedule table from the config."""
    if not isinstance(raw, dict):
        raise ScheduleError('schedule must be a table, e.g. { every = "15m" }')
    unknown = set(raw) - KEYS
    if unknown:
        raise ScheduleError(f"unknown schedule keys {sorted(unknown)} (use {sorted(KEYS)})")
    has_every, has_at = "every" in raw, "at" in raw
    if has_every == has_at:
        raise ScheduleError("schedule needs exactly one of `every` or `at`")
    days = parse_days(raw.get("days"))
    if has_at:
        if "between" in raw:
            raise ScheduleError("`between` only goes with `every`")
        at = raw["at"]
        values = at.split(",") if isinstance(at, str) else list(at)
        times = tuple(sorted({parse_time(str(v)) for v in values}))
        if not times:
            raise ScheduleError("`at` needs at least one time")
        return Schedule(at=times, days=days, raw=dict(raw))
    minutes = parse_every(raw["every"])
    between = parse_between(raw["between"]) if raw.get("between") else None
    return Schedule(every_minutes=minutes, between=between, days=days, raw=dict(raw))


def normalize(every: str | None, at: str | None, between: str | None, days: str | None) -> dict:
    """Command-line flags → the config table, validated."""
    raw: dict[str, Any] = {}
    if every:
        raw["every"] = _span_text(parse_every(every))
    if at:
        raw["at"] = [t.strftime("%H:%M") for t in sorted({parse_time(v) for v in at.split(",")})]
    if between:
        start, end = parse_between(between)
        raw["between"] = f"{start:02d}:00-{end:02d}:00"
    if days:
        parsed = parse_days(days)
        name = next((k for k, v in DAY_SETS.items() if v == parsed), None)
        raw["days"] = name or ",".join(DAY_NAMES[d] for d in parsed)
    parse(raw)
    return raw


# ----- job files ---------------------------------------------------------------

UNIT_PREFIX = "jarvis-"
LAUNCHD_PREFIX = "dev.jarvis."
CRON_MARK = "# jarvis:"


def unit_name(workflow: str) -> str:
    return f"{UNIT_PREFIX}{workflow}"


def systemd_units(
    workflow: str,
    schedule: Schedule,
    command: list[str],
    env: dict[str, str],
    log: str,
    tz: str | None = None,
) -> dict[str, str]:
    """The .service and .timer files for a systemd user timer."""
    name = unit_name(workflow)
    environment = "".join(f'Environment="{k}={v}"\n' for k, v in sorted(env.items()))
    service = (
        f"# Written by `jarvis setup schedule {workflow}`. Change it with that command.\n"
        "[Unit]\n"
        f"Description=Jarvis workflow {workflow}\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"{environment}"
        f"ExecStart={shlex.join(command)}\n"
        f"StandardOutput=append:{log}\n"
        f"StandardError=append:{log}\n"
    )
    calendar = "".join(f"OnCalendar={c}\n" for c in schedule.systemd_calendar(tz))
    timer = (
        f"# Written by `jarvis setup schedule {workflow}`: {schedule.describe()}\n"
        "[Unit]\n"
        f"Description=Jarvis workflow {workflow}: {schedule.describe()}\n\n"
        "[Timer]\n"
        f"{calendar}"
        "Persistent=true\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )
    return {f"{name}.service": service, f"{name}.timer": timer}


def launchd_plist(
    workflow: str, schedule: Schedule, command: list[str], env: dict[str, str], log: str
) -> bytes:
    return plistlib.dumps(
        {
            "Label": f"{LAUNCHD_PREFIX}{workflow}",
            "ProgramArguments": command,
            "EnvironmentVariables": env,
            "StartCalendarInterval": schedule.launchd_intervals(),
            "StandardOutPath": log,
            "StandardErrorPath": log,
            "RunAtLoad": False,
        }
    )


def cron_block(
    workflow: str, schedule: Schedule, command: list[str], env: dict[str, str]
) -> list[str]:
    """Lines for the user's crontab, each tagged so Jarvis can find and replace them."""
    prefix = " ".join(f"{k}={shlex.quote(v)}" for k, v in sorted(env.items()))
    full = f"{prefix} {shlex.join(command)}".strip()
    return [f"{line} {CRON_MARK}{workflow}" for line in schedule.cron_lines(full)]


def replace_cron(crontab: str, workflow: str, lines: list[str]) -> str:
    """The crontab with this workflow's lines replaced; every other line kept as is."""
    tag = f"{CRON_MARK}{workflow}"
    kept = [line for line in crontab.splitlines() if not line.rstrip().endswith(tag)]
    return "\n".join([*kept, *lines]).strip("\n") + "\n" if kept or lines else ""
