"""O4B.1 deterministic projections. None of these functions writes business facts."""

from calendar import monthrange
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def instant(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Timezone-aware instant required")
    return value.astimezone(UTC)


def monthly_page(anchor, zone, months, start, end, *, after=-1, limit=100):
    start, end, anchor = instant(start), instant(end), instant(anchor)
    if start > end or months < 1 or after < -1 or not 1 <= limit <= 200:
        raise ValueError("Invalid projection window, interval or cursor")
    try:
        tz = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Unknown time zone") from exc
    local, first = anchor.astimezone(tz), start.astimezone(tz)
    offset = (first.year - local.year) * 12 + first.month - local.month
    index = max(0, after + 1, offset // months)
    rows = []
    while True:
        year, month0 = divmod(local.year * 12 + local.month - 1 + index * months, 12)
        if year > 9999:
            break
        day = min(local.day, monthrange(year, month0 + 1)[1])
        target = local.replace(year=year, month=month0 + 1, day=day)
        due = target.astimezone(UTC)
        if due > end:
            break
        if due >= start:
            if due.astimezone(tz).replace(tzinfo=None) != target.replace(tzinfo=None):
                raise ValueError("Occurrence falls in a nonexistent local hour")
            if len(rows) == limit:
                return {"items": rows, "next_after": rows[-1]["ordinal"]}
            rows.append({"ordinal": index, "due_at": due.isoformat(), "local": target.isoformat(), "zone": zone})
        index += 1
    return {"items": rows, "next_after": None}


def exact(value):
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError("Non-negative exact decimal required")
    places = value.as_tuple().exponent
    if places < -8 or value.adjusted() > 15:
        raise ValueError("Value outside NUMERIC(24,8)")
    return value


def accumulated(prior, initial, reading, expected_unit, unit):
    prior, initial, reading = map(exact, (prior, initial, reading))
    if not unit or unit != expected_unit or reading < initial:
        raise ValueError("Incompatible unit or counter regression")
    return exact(prior + (reading - initial))


def threshold_page(previous, current, interval, anchor, *, after=0, limit=100):
    previous, current, interval, anchor = map(exact, (previous, current, interval, anchor))
    if not interval or current < previous or after < 0 or not 1 <= limit <= 200:
        raise ValueError("Invalid crossing or cursor")
    first = max(1, after + 1, int((previous - anchor) // interval) + 1 if previous >= anchor else 1)
    last = int((current - anchor) // interval) if current >= anchor else 0
    indices = range(first, min(last + 1, first + limit))
    return {
        "items": [{"ordinal": n, "threshold": str(anchor + n * interval)} for n in indices],
        "next_after": indices[-1] if indices and indices[-1] < last else None,
    }


def obligation_compliance(obligations, closures, start, end, cutoff):
    """Input IDs identify logical obligations, not due events or work orders."""
    start, end, cutoff = map(instant, (start, end, cutoff))
    if end < start:
        raise ValueError("Invalid reporting period")
    due = {}
    for key, value in obligations:
        value = instant(value)
        if key in due and due[key] != value:
            raise ValueError("Conflicting logical obligation dates")
        due[key] = value
    first = {}
    for key, value in closures:
        value = instant(value)
        if key in due and value <= cutoff:
            first[key] = min(first.get(key, value), value)
    rows = []
    for key, when in sorted(due.items(), key=lambda pair: (pair[1], pair[0])):
        if start <= when <= min(end, cutoff):
            closed = first.get(key)
            rows.append({"key": key, "due_at": when, "closure": closed,
                         "state": "pending" if closed is None else "on_time" if closed <= when else "late"})
    n = len(rows)
    timely = sum(row["state"] == "on_time" for row in rows)
    executed = sum(row["closure"] is not None for row in rows)
    return {"definition": "O4B1_OBLIGATIONS", "items": rows, "denominator": n,
            "on_time": timely, "late": executed - timely, "pending": n - executed,
            "on_time_pct": Decimal(100) * timely / n if n else None,
            "executed_pct": Decimal(100) * executed / n if n else None}
