import re
from datetime import datetime, timedelta

from sqlalchemy import func

from phone_log.clock import day_bounds, get_zone, to_iso, today, utcnow
from phone_log.geocode import lookup_address
from phone_log.models import Call, Location, Notification, ScreenEvent
from phone_log.parsing import normalize_direction
from phone_log.stay import find_current_stay
from phone_log.usage import build_usage, week_summary

LIMIT = 500
SCAN = 2000


def _day(value, tz):
    text = (value or "").strip()
    if text:
        try:
            return datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError:
            pass
    return today(tz)


def _digits(value):
    return re.sub(r"\D", "", value or "")


def _notification_match(row, query, app_name):
    if app_name and (row.app_name or "") != app_name:
        return False
    if not query:
        return True
    haystack = " ".join([row.app_name or "", row.package or "", row.title or "", row.body or ""]).lower()
    return query.strip().lower() in haystack


def _call_match(row, query, direction):
    if direction and row.direction != direction:
        return False
    if not query:
        return True
    text = query.strip().lower()
    if text in (row.contact_name or "").lower() or text in (row.number or "").lower():
        return True
    needle = _digits(text)
    return bool(needle) and needle in _digits(row.number)


def _max_time(session, column):
    return session.query(func.max(column)).scalar()


def _sleep_payload(sleep):
    if not sleep:
        return None
    return {
        "start": to_iso(sleep["start"]),
        "end": to_iso(sleep["end"]),
        "duration_seconds": sleep["duration_seconds"],
        "asleep_seconds": sleep.get("asleep_seconds", sleep["duration_seconds"]),
        "interruptions": [
            {
                "start": to_iso(item["start"]),
                "end": to_iso(item["end"]),
                "duration_seconds": item["duration_seconds"],
            }
            for item in sleep.get("interruptions", [])
        ],
    }


def _week_payload(row, local_date, weekdays):
    sleep = row["sleep"]
    return {
        "date": local_date.isoformat(),
        "weekday": weekdays[local_date.weekday()],
        "duration_seconds": sleep["asleep_seconds"] if sleep else 0,
        "start": to_iso(sleep["start"]) if sleep else None,
        "end": to_iso(sleep["end"]) if sleep else None,
    }


def build_summary(session, settings, args):
    tz = get_zone(settings["TIMEZONE"])
    day = _day(args.get("date"), tz)
    start, end = day_bounds(day, tz)
    query = (args.get("q") or "").strip()
    app_name = (args.get("app") or "").strip()
    call_query = (args.get("call_q") or "").strip()
    call_type = normalize_direction(args.get("call_type"))

    notifications = (
        session.query(Notification)
        .filter(Notification.received_at >= start, Notification.received_at < end)
        .order_by(Notification.received_at.desc(), Notification.id.desc())
        .limit(SCAN)
        .all()
    )
    apps = sorted({row.app_name for row in notifications if row.app_name})
    matched_notes = [row for row in notifications if _notification_match(row, query, app_name)]

    calls = (
        session.query(Call)
        .filter(Call.occurred_at >= start, Call.occurred_at < end)
        .order_by(Call.occurred_at.desc(), Call.id.desc())
        .limit(SCAN)
        .all()
    )
    matched_calls = [row for row in calls if _call_match(row, call_query, call_type)]

    track_rows = (
        session.query(Location)
        .filter(
            Location.recorded_at >= start,
            Location.recorded_at < end,
            Location.latitude.is_not(None),
            Location.longitude.is_not(None),
        )
        .order_by(Location.recorded_at.asc(), Location.id.asc())
        .all()
    )
    latest = (
        session.query(Location)
        .filter(Location.latitude.is_not(None), Location.longitude.is_not(None))
        .order_by(Location.recorded_at.desc(), Location.id.desc())
        .first()
    )
    for row in track_rows:
        if row.address:
            continue
        address = lookup_address(session, row.latitude, row.longitude, settings)
        if address:
            row.address = address
    if latest is not None and not latest.address:
        address = lookup_address(session, latest.latitude, latest.longitude, settings)
        if address:
            latest.address = address

    recent = (
        session.query(Location)
        .filter(Location.latitude.is_not(None), Location.longitude.is_not(None))
        .order_by(Location.recorded_at.desc(), Location.id.desc())
        .limit(400)
        .all()
    )
    recent.reverse()
    stay = find_current_stay(recent, utcnow())

    usage_start = start - timedelta(days=8)
    usage_end = end + timedelta(hours=18)
    screen_rows = (
        session.query(ScreenEvent)
        .filter(ScreenEvent.occurred_at >= usage_start, ScreenEvent.occurred_at < usage_end)
        .order_by(ScreenEvent.occurred_at.asc(), ScreenEvent.id.asc())
        .all()
    )
    usage = build_usage(screen_rows, start, end)
    week_rows, week_average = week_summary(screen_rows, start)
    weekdays = "월화수목금토일"

    battery_row = (
        session.query(Location)
        .filter(Location.battery.is_not(None))
        .order_by(Location.recorded_at.desc(), Location.id.desc())
        .first()
    )
    stamps = [
        stamp
        for stamp in (
            _max_time(session, Notification.created_at),
            _max_time(session, Location.created_at),
            _max_time(session, Call.created_at),
        )
        if stamp is not None
    ]

    def location_payload(row):
        return {
            "id": row.id,
            "lat": row.latitude,
            "lng": row.longitude,
            "accuracy": row.accuracy,
            "battery": row.battery,
            "address": row.address or "",
            "recorded_at": to_iso(row.recorded_at),
        }

    return {
        "ok": True,
        "timezone": getattr(tz, "key", None) or "Asia/Seoul",
        "today": today(tz).isoformat(),
        "date": day.isoformat(),
        "retention_days": settings["RETENTION_DAYS"],
        "last_seen": to_iso(max(stamps) if stamps else None),
        "battery": battery_row.battery if battery_row else None,
        "latest_location": location_payload(latest) if latest else None,
        "current_stay": (
            {
                "since": to_iso(stay["since"]),
                "until": to_iso(stay["until"]),
                "duration_seconds": stay["duration_seconds"],
                "ongoing": stay["ongoing"],
                "lat": stay["lat"],
                "lng": stay["lng"],
                "address": stay["address"],
                "points": stay["points"],
            }
            if stay
            else None
        ),
        "track": [location_payload(row) for row in track_rows],
        "usage": {
            "used_seconds": usage["used_seconds"],
            "idle_seconds": usage["idle_seconds"],
            "unknown_seconds": usage["unknown_seconds"],
            "intervals": [
                {
                    "state": item["state"],
                    "start": to_iso(item["start"]),
                    "end": to_iso(item["end"]),
                    "duration_seconds": item["duration_seconds"],
                }
                for item in usage["intervals"]
            ],
            "sleep": _sleep_payload(usage["sleep"]),
            "week": [
                _week_payload(row, day - timedelta(days=6 - index), weekdays)
                for index, row in enumerate(week_rows)
            ],
            "week_average_seconds": week_average,
        },
        "apps": apps,
        "notifications": [
            {
                "id": row.id,
                "app_name": row.app_name,
                "package": row.package,
                "title": row.title,
                "body": row.body,
                "received_at": to_iso(row.received_at),
            }
            for row in matched_notes[:LIMIT]
        ],
        "notifications_truncated": len(matched_notes) > LIMIT,
        "calls": [
            {
                "id": row.id,
                "direction": row.direction,
                "number": row.number,
                "contact_name": row.contact_name,
                "duration_seconds": row.duration_seconds,
                "occurred_at": to_iso(row.occurred_at),
            }
            for row in matched_calls[:LIMIT]
        ],
        "calls_truncated": len(matched_calls) > LIMIT,
    }
