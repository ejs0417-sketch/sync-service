import json
import re
from datetime import datetime, timezone
from urllib.parse import parse_qs

from phone_log.clock import get_zone, utcnow

DIRECTIONS = {
    "incoming": "incoming",
    "in": "incoming",
    "recv": "incoming",
    "received": "incoming",
    "receive": "incoming",
    "incoming call": "incoming",
    "call incoming": "incoming",
    "수신": "incoming",
    "outgoing": "outgoing",
    "out": "outgoing",
    "dial": "outgoing",
    "dialed": "outgoing",
    "dialled": "outgoing",
    "sent": "outgoing",
    "outgoing call": "outgoing",
    "call outgoing": "outgoing",
    "발신": "outgoing",
    "missed": "missed",
    "miss": "missed",
    "missed call": "missed",
    "call missed": "missed",
    "부재중": "missed",
    "부재": "missed",
    "rejected": "rejected",
    "reject": "rejected",
    "declined": "rejected",
    "decline": "rejected",
    "rejected call": "rejected",
    "거절": "rejected",
    "blocked": "rejected",
    "block": "rejected",
    "answered": "answered",
    "answer": "answered",
    "active": "answered",
    "connected": "answered",
    "call active": "answered",
    "연결": "answered",
    "통화중": "answered",
    "ended": "ended",
    "end": "ended",
    "hangup": "ended",
    "complete": "ended",
    "completed": "ended",
    "call ended": "ended",
    "종료": "ended",
}

TIMESTAMP_KEYS = (
    "timestamp",
    "time",
    "ts",
    "date",
    "datetime",
    "received_at",
    "posted_at",
    "occurred_at",
    "recorded_at",
    "when",
    "system_time",
    "not_timestamp",
)

NAIVE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y.%m.%d %H:%M:%S",
    "%Y.%m.%d %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d-%m-%Y %H:%M:%S",
)


def clip(value, limit):
    text = value or ""
    if len(text) <= limit:
        return text
    return text[:limit]


def as_text(value):
    if value is None or isinstance(value, dict):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return as_text(value[-1] if value else "")
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


def lowered(data):
    out = {}
    for key, value in data.items():
        out[str(key).lower()] = value
    return out


def first(data, *keys):
    folded = lowered(data)
    for key in keys:
        if key.lower() in folded:
            text = as_text(folded[key.lower()])
            if text:
                return text
    return ""


def collect(data, *keys):
    folded = lowered(data)
    values = []
    for key in keys:
        if key.lower() in folded:
            text = as_text(folded[key.lower()])
            if text:
                values.append(text)
    return values


def longest(data, *keys):
    values = collect(data, *keys)
    if not values:
        return ""
    return max(values, key=len)


def _blank_token(text):
    if not text:
        return True
    if text.startswith("{") or text.startswith("["):
        return True
    return text.lower() in {"?", "null", "none", "undefined", "nan"}


def parse_float(value):
    text = as_text(value).replace("°", "")
    if _blank_token(text):
        return None
    match = re.search(r"-?\d+(?:[.,]\d+)?", text)
    if not match:
        return None
    try:
        return float(match.group(0).replace(",", "."))
    except ValueError:
        return None


def parse_latitude(value):
    number = parse_float(value)
    if number is None or not -90 <= number <= 90:
        return None
    return round(number, 7)


def parse_longitude(value):
    number = parse_float(value)
    if number is None or not -180 <= number <= 180:
        return None
    return round(number, 7)


def parse_accuracy(value):
    number = parse_float(value)
    if number is None or number < 0 or number > 1_000_000:
        return None
    return round(number, 2)


def parse_battery(value):
    text = as_text(value).replace("%", "").strip()
    if _blank_token(text):
        return None
    number = parse_float(text)
    if number is None or not 0 <= number <= 100:
        return None
    return round(number, 1)


def parse_duration(value):
    text = as_text(value).lower().replace("초", "").strip()
    if _blank_token(text):
        return None
    if re.fullmatch(r"\d+(?:[.,]\d+)?", text):
        seconds = int(float(text.replace(",", ".")) + 0.5)
        if 0 <= seconds <= 86400 * 2:
            return seconds
        return None
    match = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", text)
    if not match:
        return None
    hours_or_minutes, minutes_or_seconds, maybe_seconds = match.groups()
    if maybe_seconds is None:
        seconds = int(hours_or_minutes) * 60 + int(minutes_or_seconds)
    else:
        seconds = int(hours_or_minutes) * 3600 + int(minutes_or_seconds) * 60 + int(maybe_seconds)
    if 0 <= seconds <= 86400 * 2:
        return seconds
    return None


def normalize_direction(value):
    text = as_text(value).strip().lower()
    if _blank_token(text):
        return ""
    mapped = DIRECTIONS.get(text)
    if mapped:
        return mapped
    return clip(text, 32)


def _assume_local(dt, tz):
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.replace(tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)


def parse_timestamp(value, tz_name):
    tz = get_zone(tz_name)
    text = as_text(value)
    if _blank_token(text):
        return utcnow()
    if re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        number = float(text)
        if number > 1e14:
            return utcnow()
        if number > 1e12:
            number = number / 1000.0
        if number < 0:
            return utcnow()
        try:
            return datetime.fromtimestamp(number, timezone.utc).replace(tzinfo=None)
        except (OverflowError, OSError, ValueError):
            return utcnow()
    candidate = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(candidate)
        return _assume_local(parsed, tz)
    except ValueError:
        pass
    for fmt in NAIVE_FORMATS:
        try:
            return _assume_local(datetime.strptime(text, fmt), tz)
        except ValueError:
            continue
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            clock = datetime.strptime(text, fmt)
        except ValueError:
            continue
        now_local = datetime.now(tz)
        combined = now_local.replace(
            hour=clock.hour, minute=clock.minute, second=clock.second, microsecond=0
        )
        return combined.astimezone(timezone.utc).replace(tzinfo=None)
    return utcnow()


def _loads_json(raw):
    try:
        return json.loads(raw, strict=False)
    except json.JSONDecodeError:
        fixed = raw.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")
        return json.loads(fixed, strict=False)


def payload_from_request(request):
    data = {key: request.args.get(key) for key in request.args}

    raw = request.get_data(cache=True, as_text=True) or ""
    stripped = raw.lstrip("\ufeff").strip()
    ctype = (request.mimetype or "").lower()
    looked_like_json = ctype == "application/json" or (
        (stripped.startswith("{") and stripped.endswith("}"))
        or (stripped.startswith("[") and stripped.endswith("]"))
    )

    body = None
    if looked_like_json and stripped:
        try:
            loaded = _loads_json(stripped)
        except json.JSONDecodeError:
            return None, "invalid_json"
        if isinstance(loaded, list):
            return loaded, None
        body = loaded if isinstance(loaded, dict) else {}
    elif ctype in {"application/x-www-form-urlencoded", "multipart/form-data"}:
        body = request.form.to_dict(flat=True)
    elif ctype == "text/plain":
        body = {"text": stripped} if stripped else {}
    elif stripped and "=" in stripped and "\n" not in stripped and ctype in {"", "application/octet-stream"}:
        parsed = parse_qs(stripped, keep_blank_values=True)
        if parsed:
            body = {key: values[-1] for key, values in parsed.items()}
        else:
            body = {"text": stripped}
    elif stripped:
        body = {"text": stripped}

    if body:
        data.update(body)
    return data, None


def notification_fields(data, tz_name):
    return {
        "app_name": clip(first(data, "app", "app_name", "appname", "application", "not_app_name"), 200),
        "package": clip(
            first(data, "package", "package_name", "packagename", "app_package", "pkg", "not_app_package"),
            200,
        ),
        "title": clip(first(data, "title", "subject", "notification_title", "not_title"), 500),
        "body": clip(
            longest(
                data,
                "text",
                "body",
                "message",
                "content",
                "notification",
                "big_text",
                "bigtext",
                "not_text_big",
                "ticker",
            ),
            8000,
        ),
        "received_at": parse_timestamp(first(data, *TIMESTAMP_KEYS), tz_name),
    }


def location_fields(data, tz_name):
    return {
        "latitude": parse_latitude(first(data, "lat", "latitude", "gps_lat", "y")),
        "longitude": parse_longitude(
            first(data, "lng", "lon", "long", "longitude", "gps_lng", "gps_lon", "x")
        ),
        "accuracy": parse_accuracy(
            first(data, "accuracy", "acc", "accuracy_m", "location_accuracy", "precision", "uncertainty")
        ),
        "battery": parse_battery(
            first(data, "battery", "battery_pct", "battery_level", "battery_percent", "batt", "level")
        ),
        "recorded_at": parse_timestamp(first(data, *TIMESTAMP_KEYS), tz_name),
    }


def call_fields(data, tz_name):
    return {
        "direction": normalize_direction(
            first(data, "direction", "type", "call_type", "status", "kind", "dir", "event")
        ),
        "number": clip(
            first(data, "number", "phone", "phone_number", "tel", "call_number", "caller", "msisdn"),
            80,
        ),
        "contact_name": clip(
            first(data, "name", "contact", "contact_name", "call_name", "display_name", "caller_name"),
            200,
        ),
        "duration_seconds": parse_duration(
            first(data, "duration", "duration_seconds", "duration_sec", "seconds", "call_duration", "secs", "length")
        ),
        "occurred_at": parse_timestamp(first(data, *TIMESTAMP_KEYS), tz_name),
    }


SCREEN_KINDS = {
    "screen_on": "screen_on",
    "on": "screen_on",
    "screenon": "screen_on",
    "screen_off": "screen_off",
    "off": "screen_off",
    "screenoff": "screen_off",
    "user_present": "user_present",
    "present": "user_present",
    "unlock": "user_present",
    "unlocked": "user_present",
    "ping": "ping",
    "status": "ping",
    "heartbeat": "ping",
}


def _interactive(value):
    text = as_text(value).strip().lower()
    if text in {"1", "true", "yes", "on", "screen_on", "active"}:
        return True
    if text in {"0", "false", "no", "off", "screen_off", "idle"}:
        return False
    return None


def screen_fields(data, tz_name):
    raw_kind = first(data, "event", "kind", "type", "action", "state").lower()
    kind = SCREEN_KINDS.get(raw_kind, "ping" if raw_kind in {"", "ping"} else raw_kind[:32] or "ping")
    if kind not in {"screen_on", "screen_off", "user_present", "ping"}:
        kind = "ping"
    interactive = _interactive(first(data, "interactive", "screen", "display"))
    if interactive is None and kind == "screen_on":
        interactive = True
    if interactive is None and kind == "screen_off":
        interactive = False
    return {
        "kind": kind,
        "interactive": interactive,
        "occurred_at": parse_timestamp(first(data, *TIMESTAMP_KEYS), tz_name),
    }


def client_reference(data, kind):
    explicit = first(data, "client_id", "clientId", "dedupe_key", "idempotency_key")
    if explicit and not _blank_token(explicit):
        return clip(explicit, 80)
    if kind == "call":
        raw = first(data, "call_log_id", "callLogId", "log_id")
        if raw and not _blank_token(raw) and re.fullmatch(r"[A-Za-z0-9:_-]{1,64}", raw):
            return clip("call:" + raw, 80)
    return None


def split_payload(data, limit=100):
    if isinstance(data, list):
        rows = [row for row in data if isinstance(row, dict)]
        return rows[:limit], True, len(rows) > limit
    if isinstance(data, dict):
        for key in ("items", "events", "batch"):
            value = data.get(key)
            if isinstance(value, list):
                rows = [row for row in value if isinstance(row, dict)]
                return rows[:limit], True, len(rows) > limit
        return [data], False, False
    return [], False, False
