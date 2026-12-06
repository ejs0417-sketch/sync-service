from sqlalchemy.exc import IntegrityError

from phone_log.clock import utcnow
from phone_log.models import Call, Location, Notification, ScreenEvent
from phone_log.parsing import (
    call_fields,
    client_reference,
    location_fields,
    notification_fields,
    screen_fields,
)


def _save(session, model, client_id, factory):
    if client_id:
        existing = session.query(model).filter(model.client_id == client_id).one_or_none()
        if existing:
            return existing.id, False
    try:
        with session.begin_nested():
            row = factory(client_id)
            session.add(row)
            session.flush()
            row_id = row.id
        return row_id, True
    except IntegrityError:
        if not client_id:
            raise
        existing = session.query(model).filter(model.client_id == client_id).one_or_none()
        if existing:
            return existing.id, False
        raise


def store_notification(session, data, settings):
    return _save(
        session,
        Notification,
        client_reference(data, "notification"),
        lambda client_id: Notification(
            created_at=utcnow(),
            client_id=client_id,
            **notification_fields(data, settings["TIMEZONE"]),
        ),
    )


def store_location(session, data, settings):
    return _save(
        session,
        Location,
        client_reference(data, "location"),
        lambda client_id: Location(
            address=None,
            created_at=utcnow(),
            client_id=client_id,
            **location_fields(data, settings["TIMEZONE"]),
        ),
    )


def store_screen(session, data, settings):
    return _save(
        session,
        ScreenEvent,
        client_reference(data, "screen"),
        lambda client_id: ScreenEvent(
            created_at=utcnow(),
            client_id=client_id,
            **screen_fields(data, settings["TIMEZONE"]),
        ),
    )


def store_call(session, data, settings):
    return _save(
        session,
        Call,
        client_reference(data, "call"),
        lambda client_id: Call(
            created_at=utcnow(),
            client_id=client_id,
            **call_fields(data, settings["TIMEZONE"]),
        ),
    )
