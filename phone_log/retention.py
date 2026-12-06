import threading
import time
from datetime import timedelta

from phone_log.clock import utcnow
from phone_log.db import session_scope
from phone_log.models import Call, GeocodeCache, Location, Notification, ScreenEvent


def purge_old(session, *, days, now=None):
    if not days or days <= 0:
        return {"notifications": 0, "locations": 0, "calls": 0, "screen": 0, "geocode": 0}
    cutoff = (now or utcnow()) - timedelta(days=days)
    counts = {
        "notifications": session.query(Notification)
        .filter(Notification.received_at < cutoff)
        .delete(synchronize_session=False),
        "locations": session.query(Location)
        .filter(Location.recorded_at < cutoff)
        .delete(synchronize_session=False),
        "calls": session.query(Call).filter(Call.occurred_at < cutoff).delete(synchronize_session=False),
        "screen": session.query(ScreenEvent)
        .filter(ScreenEvent.occurred_at < cutoff)
        .delete(synchronize_session=False),
        "geocode": session.query(GeocodeCache)
        .filter(GeocodeCache.fetched_at < cutoff)
        .delete(synchronize_session=False),
    }
    return counts


def run_purge(app):
    days = app.config["SETTINGS"]["RETENTION_DAYS"]
    with session_scope() as session:
        counts = purge_old(session, days=days)
    removed = sum(counts.values())
    if removed:
        app.logger.info("retention removed %s rows", removed)


def start_retention(app):
    def loop():
        while True:
            time.sleep(3600)
            try:
                with app.app_context():
                    run_purge(app)
            except Exception:
                app.logger.exception("retention failed")

    thread = threading.Thread(target=loop, name="retention", daemon=True)
    thread.start()
