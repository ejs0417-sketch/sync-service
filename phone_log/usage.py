from datetime import timedelta

CARRY_LIMITS = {
    "used": timedelta(hours=3),
    "idle": timedelta(hours=18),
}
MIN_SLEEP = timedelta(minutes=60)


def event_state(kind, interactive):
    if kind in {"screen_on", "user_present"}:
        return "used"
    if kind == "screen_off":
        return "idle"
    if kind == "ping":
        if interactive is True:
            return "used"
        if interactive is False:
            return "idle"
    return None


def _clip(start, end, window_start, window_end):
    clipped_start = max(start, window_start)
    clipped_end = min(end, window_end)
    if clipped_end <= clipped_start:
        return None
    return clipped_start, clipped_end


def _longest_night(joined, night_windows):
    """Join idle stretches that are only broken by brief phone use."""
    sessions = []
    current = None
    pending = []
    for state, start, end in joined:
        brief_use = state == "used" and (end - start) < timedelta(minutes=30)
        if state == "idle":
            if current is None:
                current = {"start": start, "end": end, "awake": []}
            else:
                current["awake"].extend(pending)
                current["end"] = end
            pending = []
        elif brief_use and current is not None:
            pending.append((start, end))
        else:
            if current is not None:
                sessions.append(current)
            current = None
            pending = []
    if current is not None:
        sessions.append(current)

    sleep = None
    for session in sessions:
        start = session["start"]
        end = session["end"]
        if end - start < MIN_SLEEP:
            continue
        if not any(_clip(start, end, window[0], window[1]) for window in night_windows):
            continue
        interruptions = []
        awake = 0
        for awake_start, awake_end in session["awake"]:
            clipped = _clip(awake_start, awake_end, start, end)
            if not clipped:
                continue
            seconds = int((clipped[1] - clipped[0]).total_seconds())
            if seconds < 60:
                continue
            awake += seconds
            interruptions.append(
                {"start": clipped[0], "end": clipped[1], "duration_seconds": seconds}
            )
        duration = int((end - start).total_seconds())
        if sleep is None or duration > sleep["duration_seconds"]:
            sleep = {
                "start": start,
                "end": end,
                "duration_seconds": duration,
                "asleep_seconds": max(0, duration - awake),
                "interruptions": interruptions,
            }
    return sleep


def build_usage(events, day_start, day_end):
    """Build a day's used/idle timeline and the longest overnight idle stretch.

    ``events`` may extend outside the day so the state at midnight is known.
    Idle is time the phone was not being used. It is not a sleep measurement.
    """
    points = []
    for event in events:
        state = event_state(getattr(event, "kind", None), getattr(event, "interactive", None))
        occurred = getattr(event, "occurred_at", None)
        if state and occurred is not None:
            points.append((occurred, state))
    points.sort(key=lambda item: item[0])

    raw = []
    for index, (moment, state) in enumerate(points):
        if index + 1 < len(points):
            nxt = points[index + 1][0]
            limit = CARRY_LIMITS[state]
        else:
            nxt = moment + timedelta(minutes=30)
            limit = timedelta(minutes=30)
        if nxt - moment <= limit:
            raw.append((state, moment, nxt))
        else:
            raw.append((state, moment, moment + limit))
            if index + 1 < len(points):
                raw.append(("unknown", moment + limit, nxt))

    day_parts = []
    for state, start, end in raw:
        clipped = _clip(start, end, day_start, day_end)
        if clipped:
            day_parts.append((state, clipped[0], clipped[1]))
    covered = []
    if not day_parts:
        covered.append(("unknown", day_start, day_end))
    else:
        if day_parts[0][1] > day_start:
            covered.append(("unknown", day_start, day_parts[0][1]))
        covered.extend(day_parts)
        if day_parts[-1][2] < day_end:
            covered.append(("unknown", day_parts[-1][2], day_end))
    merged = []
    for state, start, end in covered:
        if merged and merged[-1][0] == state and merged[-1][2] == start:
            merged[-1] = (state, merged[-1][1], end)
        else:
            merged.append((state, start, end))

    totals = {"used": 0, "idle": 0, "unknown": 0}
    intervals = []
    for state, start, end in merged:
        seconds = int((end - start).total_seconds())
        totals[state] = totals.get(state, 0) + seconds
        intervals.append({"state": state, "start": start, "end": end, "duration_seconds": seconds})

    joined = []
    for state, start, end in raw:
        if joined and joined[-1][0] == state and joined[-1][2] == start:
            joined[-1] = (state, joined[-1][1], end)
        else:
            joined.append((state, start, end))

    night_windows = (
        (day_start - timedelta(hours=4), day_start + timedelta(hours=12)),
        (day_start + timedelta(hours=20), day_end + timedelta(hours=12)),
    )
    sleep = _longest_night(joined, night_windows)

    return {
        "used_seconds": totals["used"],
        "idle_seconds": totals["idle"],
        "unknown_seconds": totals["unknown"],
        "intervals": intervals,
        "sleep": sleep,
    }


def week_summary(events, day_start):
    """Seven nights ending on the day that starts at ``day_start``."""
    days = []
    for offset in range(6, -1, -1):
        start = day_start - timedelta(days=offset)
        usage = build_usage(events, start, start + timedelta(days=1))
        days.append({"start": start, "sleep": usage["sleep"]})
    samples = [day["sleep"]["asleep_seconds"] for day in days if day["sleep"]]
    average = int(sum(samples) / len(samples)) if samples else None
    return days, average
