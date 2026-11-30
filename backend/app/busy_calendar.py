"""Convert an iCalendar snapshot to local busy intervals without retaining event details."""
from datetime import date, datetime, time, timedelta

from icalendar import Calendar
import recurring_ical_events
from tzlocal import get_localzone

TIMEZONE = get_localzone()
HORIZON_DAYS = 366
MAX_OCCURRENCES = 10000


class SnapshotError(ValueError):
    pass


def local_now() -> datetime:
    return datetime.now(TIMEZONE).replace(tzinfo=None)


def _local_time(value: date) -> datetime:
    if not isinstance(value, datetime):
        return datetime.combine(value, time.min)
    return value.astimezone(TIMEZONE).replace(tzinfo=None) if value.tzinfo else value


def import_intervals(text: str, today: date) -> list[tuple[datetime, datetime]]:
    start = datetime.combine(today, time.min)
    stop = start + timedelta(days=HORIZON_DAYS)
    try:
        calendar = Calendar.from_ical(text.lstrip("\ufeff"))
        if calendar.name != "VCALENDAR" or len(calendar.subcomponents) > 5000:
            raise ValueError
        for event in calendar.walk("VEVENT"):
            if not event.get("UID") or event.errors:
                raise ValueError
            if str(event.get("STATUS", "")).upper() == "CANCELLED":
                continue
            rule = event.get("RRULE")
            if rule and any(freq in ("SECONDLY", "MINUTELY") for freq in rule.get("FREQ", [])):
                raise SnapshotError("日历包含按分钟或秒重复的事件，请导出不含这些规则的日历后再试。")
            for prop in ("DTSTART", "DTEND", "RECURRENCE-ID"):
                value = event.get(prop)
                if value and value.params.get("TZID") and isinstance(value.dt, datetime) and value.dt.tzinfo is None:
                    raise ValueError
        if str(calendar.get("PRODID", "")).startswith("-//PaceFit//"):
            raise SnapshotError("这是 PaceFit 导出的学习日历，已保存的学习时段会自动避让。")
        pages = recurring_ical_events.of(calendar).paginate(
            250, earliest_end=start.replace(tzinfo=TIMEZONE), latest_start=stop.replace(tzinfo=TIMEZONE))
        intervals = []
        count = 0
        for page in pages:
            for event in page:
                count += 1
                if count > MAX_OCCURRENCES:
                    raise SnapshotError("一年内的日历事件超过 10,000 条，请导出较小的日历后再试。")
                if (str(event.get("STATUS", "")).upper() == "CANCELLED" or
                        str(event.get("TRANSP", "")).upper() == "TRANSPARENT" or
                        str(event.get("UID", "")).endswith("@pacefit.local")):
                    continue
                actual_start, actual_end = event.start, event.end
                s, e = _local_time(actual_start), _local_time(actual_end)
                if isinstance(actual_start, datetime) and isinstance(actual_end, datetime):
                    # A fall-back transition can make a real interval appear to go backwards.
                    if e <= s and actual_start.tzinfo and actual_end.tzinfo and actual_end.timestamp() > actual_start.timestamp():
                        s = min(s, e).replace(minute=0, second=0, microsecond=0)
                        e = s + timedelta(hours=1)
                s, e = max(s, start), min(e, stop)
                if s < e:
                    intervals.append((s, e))
    except SnapshotError:
        raise
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError) as exc:
        raise SnapshotError("无法读取日历或其中的时区。请从日历应用重新导出 .ics 文件。") from exc
    return _merge(intervals)


def _merge(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[tuple[datetime, datetime]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def summary(conn) -> dict | None:
    row = conn.execute("""
        SELECT *, (SELECT COUNT(*) FROM calendar_busy) AS busy_count
        FROM calendar_snapshot WHERE id=1""").fetchone()
    if row is None:
        return None
    return {**dict(row), "active": row["timezone"] == str(TIMEZONE)}


def intervals(conn) -> list[tuple[datetime, datetime]]:
    if not conn.execute("SELECT 1 FROM calendar_snapshot WHERE id=1 AND timezone=?", (str(TIMEZONE),)).fetchone():
        return []
    return [(datetime.fromisoformat(row["start_at"]), datetime.fromisoformat(row["end_at"]))
            for row in conn.execute("SELECT start_at, end_at FROM calendar_busy ORDER BY start_at")]
