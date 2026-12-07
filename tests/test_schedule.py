import plistlib
import subprocess
from datetime import datetime, time

import pytest

from jarvis import jobs
from jarvis import schedule as s


def test_parse_every_with_window_and_days():
    sched = s.parse({"every": "15m", "between": "07:00-22:00", "days": "weekdays"})
    assert sched.every_minutes == 15 and sched.between == (7, 22) and sched.days == (0, 1, 2, 3, 4)
    assert sched.times()[0] == time(7) and sched.times()[-1] == time(21, 45)
    assert sched.describe() == "weekdays, every 15m from 07:00 to 22:00"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("14:00", time(14)),
        ("9:30", time(9, 30)),
        ("2pm", time(14)),
        ("12am", time(0)),
        ("2:30 PM", time(14, 30)),
        ("10", time(10)),
    ],
)
def test_parse_time(text, expected):
    assert s.parse_time(text) == expected


@pytest.mark.parametrize(
    "raw,message",
    [
        ({}, "exactly one"),
        ({"every": "15m", "at": ["10:00"]}, "exactly one"),
        ({"every": "7m"}, "divide an hour"),
        ({"every": "5h"}, "divide a day"),
        ({"every": "2m"}, "at least 5m"),
        ({"at": ["25:00"]}, "not a time"),
        ({"at": ["10:00"], "between": "07:00-22:00"}, "only goes with"),
        ({"every": "15m", "between": "22:00-07:00"}, "forward"),
        ({"every": "15m", "days": "someday"}, "unknown day"),
        ({"every": "15m", "when": "x"}, "unknown schedule keys"),
    ],
)
def test_parse_rejects(raw, message):
    with pytest.raises(s.ScheduleError, match=message):
        s.parse(raw)


def test_normalize_from_flags():
    assert s.normalize(None, "2pm, 10:00,18:00", None, "mon,wed,fri") == {
        "at": ["10:00", "14:00", "18:00"],
        "days": "mon,wed,fri",
    }
    assert s.normalize("1h", None, "08:00-20:00", "weekdays") == {
        "every": "1h",
        "between": "08:00-20:00",
        "days": "weekdays",
    }


def test_slot_matches_nearby_scheduled_time_only():
    sched = s.parse({"at": ["10:00", "14:00", "18:00"], "days": "weekdays"})
    monday = datetime(2026, 12, 7, 14, 3)
    assert sched.slot(monday) == time(14)
    assert sched.slot(monday.replace(hour=12)) is None  # a manual run
    assert sched.slot(datetime(2026, 12, 6, 14, 0)) is None  # Sunday


def test_formats():
    every = s.parse({"every": "15m", "between": "07:00-22:00", "days": "weekdays"})
    assert every.systemd_calendar("America/Edmonton") == [
        "Mon,Tue,Wed,Thu,Fri *-*-* 07..21:00/15:00 America/Edmonton"
    ]
    assert every.cron_lines("run") == ["*/15 7-21 * * 1,2,3,4,5 run"]
    assert len(every.launchd_intervals()) == 5 * 60
    assert every.launchd_intervals()[0] == {"Weekday": 1, "Hour": 7, "Minute": 0}

    hours = s.parse({"every": "2h"})
    assert hours.systemd_calendar() == ["*-*-* 00..23/2:00:00"]
    assert hours.cron_lines("run") == ["0 0-23/2 * * * run"]

    at = s.parse({"at": ["10:00", "18:30"]})
    assert at.systemd_calendar() == ["*-*-* 10:00:00", "*-*-* 18:30:00"]
    assert at.cron_lines("run") == ["0 10 * * * run", "30 18 * * * run"]
    assert at.launchd_intervals() == [{"Hour": 10, "Minute": 0}, {"Hour": 18, "Minute": 30}]


def test_job_files():
    sched = s.parse({"at": ["10:00"]})
    units = s.systemd_units(
        "mail-check",
        sched,
        ["/bin/jarvis", "run", "mail-check"],
        {"PATH": "/usr/bin"},
        "/log",
        "America/Edmonton",
    )
    service, timer = units["jarvis-mail-check.service"], units["jarvis-mail-check.timer"]
    assert (
        "ExecStart=/bin/jarvis run mail-check" in service
        and 'Environment="PATH=/usr/bin"' in service
    )
    assert "OnCalendar=*-*-* 10:00:00 America/Edmonton" in timer and "Persistent=true" in timer
    plist = plistlib.loads(s.launchd_plist("m", sched, ["/bin/jarvis"], {"PATH": "/x"}, "/log"))
    assert plist["Label"] == "dev.jarvis.m" and plist["StartCalendarInterval"] == [
        {"Hour": 10, "Minute": 0}
    ]


def test_replace_cron_keeps_other_lines():
    existing = "MAILTO=me\n0 1 * * * backup\n0 9 * * * old # jarvis:morning\n"
    out = s.replace_cron(existing, "morning", ["0 10 * * * new # jarvis:morning"])
    assert out == "MAILTO=me\n0 1 * * * backup\n0 10 * * * new # jarvis:morning\n"
    assert s.replace_cron(out, "morning", []) == "MAILTO=me\n0 1 * * * backup\n"
    assert "backup" in s.replace_cron(existing, "other", [])


class FakeRunner:
    def __init__(self, crontab: str = ""):
        self.calls: list[list[str]] = []
        self.crontab = crontab

    def __call__(self, argv, stdin=None):
        self.calls.append(argv)
        if argv[:2] == ["crontab", "-l"]:
            return subprocess.CompletedProcess(argv, 0 if self.crontab else 1, self.crontab, "")
        if argv[:2] == ["crontab", "-"]:
            self.crontab = stdin
        return subprocess.CompletedProcess(argv, 0, "", "")


def test_install_systemd(tmp_path):
    run = FakeRunner()
    sched = s.parse({"every": "15m"})
    result = jobs.install(
        "mail-check",
        sched,
        ["/bin/jarvis", "run", "mail-check"],
        {},
        tmp_path / "logs/x.log",
        kind="systemd",
        home=tmp_path,
        run=run,
    )
    timer = tmp_path / ".config/systemd/user/jarvis-mail-check.timer"
    assert timer.exists() and result["backend"] == "systemd"
    assert ["systemctl", "--user", "enable", "--now", "jarvis-mail-check.timer"] in run.calls
    assert jobs.installed("mail-check", kind="systemd", home=tmp_path, run=run)
    jobs.uninstall("mail-check", kind="systemd", home=tmp_path, run=run)
    assert not timer.exists()


def test_install_cron(tmp_path):
    run = FakeRunner("0 1 * * * backup\n")
    sched = s.parse({"at": ["10:00"]})
    jobs.install(
        "morning",
        sched,
        ["/bin/jarvis", "run", "morning"],
        {"PATH": "/usr/bin"},
        tmp_path / "x.log",
        kind="cron",
        home=tmp_path,
        run=run,
    )
    assert (
        "backup" in run.crontab
        and "PATH=/usr/bin /bin/jarvis run morning # jarvis:morning" in run.crontab
    )
    assert jobs.installed("morning", kind="cron", run=run)
    jobs.uninstall("morning", kind="cron", run=run)
    assert run.crontab == "0 1 * * * backup\n"


def test_install_failure_is_reported(tmp_path):
    def failing(argv, stdin=None):
        return subprocess.CompletedProcess(argv, 1, "", "Failed to connect to bus")

    with pytest.raises(jobs.JobError, match="connect to bus"):
        jobs.install(
            "m",
            s.parse({"every": "1h"}),
            ["x"],
            {},
            tmp_path / "l",
            kind="systemd",
            home=tmp_path,
            run=failing,
        )
