import json
import logging
import threading
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy.exc import IntegrityError

from phone_log.clock import utcnow
from phone_log.models import GeocodeCache

logger = logging.getLogger("phone_log.geocode")
_lock = threading.Lock()
_last_request = 0.0


def bucket(lat, lng):
    return f"{round(lat, 4):.4f}", f"{round(lng, 4):.4f}"


def _take_slot():
    global _last_request
    with _lock:
        now = time.monotonic()
        if now - _last_request < 1.1:
            return False
        _last_request = now
        return True


def lookup_address(session, lat, lng, settings):
    if not settings.get("NOMINATIM_ENABLED"):
        return None
    if lat is None or lng is None:
        return None
    lat_key, lng_key = bucket(lat, lng)
    cached = session.query(GeocodeCache).filter_by(lat_key=lat_key, lng_key=lng_key).one_or_none()
    if cached:
        return cached.address or None
    if not _take_slot():
        return None
    query = urlencode(
        {
            "format": "jsonv2",
            "lat": f"{lat:.6f}",
            "lon": f"{lng:.6f}",
            "zoom": "18",
            "addressdetails": "0",
        }
    )
    url = f"https://nominatim.openstreetmap.org/reverse?{query}"
    req = Request(
        url,
        headers={
            "User-Agent": settings.get("NOMINATIM_USER_AGENT") or "PhoneLog/1.0",
            "Accept-Language": "ko,en",
        },
    )
    try:
        with urlopen(req, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except (URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        logger.warning("reverse geocode failed")
        return None
    address = str(payload.get("display_name") or "").strip()[:500]
    if not address:
        return None
    try:
        with session.begin_nested():
            session.add(
                GeocodeCache(lat_key=lat_key, lng_key=lng_key, address=address, fetched_at=utcnow())
            )
    except IntegrityError:
        cached = session.query(GeocodeCache).filter_by(lat_key=lat_key, lng_key=lng_key).one_or_none()
        return cached.address if cached else address
    return address
