import math
from datetime import timedelta

STAY_RADIUS_M = 80
STAY_FRESH = timedelta(minutes=20)
STAY_MAX_GAP = timedelta(minutes=30)


def haversine_m(lat1, lng1, lat2, lng2):
    radius = 6371000
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lng / 2) ** 2
    return 2 * radius * math.asin(min(1, math.sqrt(a)))


def find_current_stay(rows, now, radius_m=STAY_RADIUS_M, fresh=STAY_FRESH, max_gap=STAY_MAX_GAP):
    """Return the trailing run of points that are still at the latest place.

    Points must be chronological. A point counts when it is within ``radius_m``
    of the latest point and no more than ``max_gap`` after the previous kept
    point. One point is not a stay.
    """
    usable = [row for row in rows if row.latitude is not None and row.longitude is not None]
    if len(usable) < 2:
        return None
    latest = usable[-1]
    stay = [latest]
    newer = latest
    for row in reversed(usable[:-1]):
        if newer.recorded_at - row.recorded_at > max_gap:
            break
        if haversine_m(row.latitude, row.longitude, latest.latitude, latest.longitude) <= radius_m:
            stay.append(row)
            newer = row
        else:
            break
    stay.reverse()
    if len(stay) < 2:
        return None
    started = stay[0].recorded_at
    ended = stay[-1].recorded_at
    ongoing = (now - ended) <= fresh
    until = now if ongoing else ended
    return {
        "since": started,
        "until": until,
        "duration_seconds": max(0, int((until - started).total_seconds())),
        "ongoing": ongoing,
        "lat": latest.latitude,
        "lng": latest.longitude,
        "address": latest.address or "",
        "points": len(stay),
    }
