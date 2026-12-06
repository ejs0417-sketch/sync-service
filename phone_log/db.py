from contextlib import contextmanager
from pathlib import Path

from flask import current_app
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from phone_log.models import Base


def normalize_database_url(url):
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and not url.startswith("postgresql+"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def ensure_sqlite_parent(url):
    if not url.startswith("sqlite:///"):
        return
    path = url[len("sqlite:///") :]
    if path.startswith(":memory:"):
        return
    parent = Path(path).parent
    if str(parent) not in {"", "."}:
        parent.mkdir(parents=True, exist_ok=True)


def make_engine(url):
    normalized = normalize_database_url(url)
    ensure_sqlite_parent(normalized)
    kwargs = {"pool_pre_ping": True, "future": True}
    if normalized.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    engine = create_engine(normalized, **kwargs)
    Base.metadata.create_all(engine)
    ensure_client_id_columns(engine)
    return engine


def ensure_client_id_columns(engine):
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in ("notifications", "locations", "calls"):
            if not inspector.has_table(table):
                continue
            names = {column["name"] for column in inspector.get_columns(table)}
            if "client_id" not in names:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN client_id VARCHAR(80)"))
            conn.execute(
                text(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS uq_{table}_client_id ON {table} (client_id)"
                )
            )


@contextmanager
def session_scope():
    Session = current_app.extensions["db_session"]
    session = Session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_database(app, url):
    engine = make_engine(url)
    app.extensions["db_engine"] = engine
    app.extensions["db_session"] = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    dialect = "sqlite" if url.startswith("sqlite") else "postgresql"
    app.logger.info("database ready (%s)", dialect)
