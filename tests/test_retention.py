from datetime import datetime, timedelta

from phone_log.clock import utcnow
from phone_log.db import session_scope
from phone_log.models import Call, GeocodeCache, Location, Notification
from phone_log.retention import purge_old


def test_purge_removes_only_old_rows(app):
    fresh = utcnow()
    old = fresh - timedelta(days=40)
    cutoff_edge = fresh - timedelta(days=30)
    with app.app_context():
        with session_scope() as db:
            db.add(Notification(app_name="old", package="", title="", body="", received_at=old, created_at=old))
            db.add(Notification(app_name="new", package="", title="", body="", received_at=fresh, created_at=fresh))
            db.add(Location(latitude=1, longitude=2, accuracy=3, battery=10, address=None, recorded_at=old, created_at=old))
            db.add(Location(latitude=3, longitude=4, accuracy=5, battery=90, address=None, recorded_at=fresh, created_at=fresh))
            db.add(Call(direction="missed", number="1", contact_name="옛", duration_seconds=0, occurred_at=old, created_at=old))
            db.add(Call(direction="incoming", number="2", contact_name="새", duration_seconds=4, occurred_at=cutoff_edge, created_at=fresh))
            db.add(GeocodeCache(lat_key="1.0000", lng_key="2.0000", address="오래됨", fetched_at=old))
            db.add(GeocodeCache(lat_key="3.0000", lng_key="4.0000", address="최근", fetched_at=fresh))
        with session_scope() as db:
            counts = purge_old(db, days=30, now=fresh)
        assert counts["notifications"] == 1
        assert counts["locations"] == 1
        assert counts["calls"] == 1
        assert counts["geocode"] == 1
        with session_scope() as db:
            assert [row.app_name for row in db.query(Notification).all()] == ["new"]
            assert db.query(Location).count() == 1
            assert db.query(Call).one().contact_name == "새"
            assert db.query(GeocodeCache).one().address == "최근"


def test_zero_retention_keeps_everything(app):
    old = datetime(2020, 1, 1)
    with app.app_context():
        with session_scope() as db:
            db.add(Call(direction="ended", number="", contact_name="", duration_seconds=None, occurred_at=old, created_at=old))
        with session_scope() as db:
            counts = purge_old(db, days=0, now=utcnow())
        assert counts == {"notifications": 0, "locations": 0, "calls": 0, "screen": 0, "geocode": 0}
        with session_scope() as db:
            assert db.query(Call).count() == 1
