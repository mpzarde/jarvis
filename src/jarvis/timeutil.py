"""Time windows: "24h", "2d", "today", or an ISO timestamp."""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta, tzinfo

_SPAN = re.compile(r"^\s*(\d+)\s*([mhdwy])\s*$")
_UNITS = {"m": "minutes", "h": "hours", "d": "days", "w": "weeks", "y": "years"}


def parse_span(text: str) -> timedelta:
    match = _SPAN.match(text or "")
    if not match:
        raise ValueError(f"not a span: {text!r} (use e.g. 30m, 24h, 2d, 1w, 1y)")
    amount, unit = match.groups()
    if unit == "y":
        return timedelta(days=365 * int(amount))
    return timedelta(**{_UNITS[unit]: int(amount)})


def _absolute(text: str, now: datetime, tz: tzinfo, *, forward: bool) -> datetime:
    text = (text or "").strip()
    if text == "now":
        return now
    if text == "today":
        day = now.date()
        return datetime.combine(day, time.max if forward else time.min, tz)
    if text == "tomorrow":
        day = now.date() + timedelta(days=1)
        return datetime.combine(day, time.max if forward else time.min, tz)
    try:
        span = parse_span(text)
    except ValueError:
        pass
    else:
        return now + span if forward else now - span
    try:
        value = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(
            f"bad time {text!r}: use a span (24h, 2d), now, today, tomorrow, or ISO"
        ) from exc
    return value if value.tzinfo else value.replace(tzinfo=tz)


def window(since: str, until: str, now: datetime, tz: tzinfo) -> tuple[datetime, datetime]:
    """`since` counts back from now, `until` counts forward from now."""
    start = _absolute(since, now, tz, forward=False)
    end = _absolute(until, now, tz, forward=True)
    if end < start:
        raise ValueError(f"window ends before it starts: {since!r} .. {until!r}")
    return start, end
