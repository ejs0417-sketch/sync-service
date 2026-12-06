from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_zone(name):
    try:
        return ZoneInfo(name or "Asia/Seoul")
    except Exception:
        return ZoneInfo("Asia/Seoul")


def today(tz):
    return datetime.now(tz).date()


def day_bounds(day, tz):
    start = datetime(day.year, day.month, day.day, tzinfo=tz)
    end = start + timedelta(days=1)
    return (
        start.astimezone(timezone.utc).replace(tzinfo=None),
        end.astimezone(timezone.utc).replace(tzinfo=None),
    )


def to_iso(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
