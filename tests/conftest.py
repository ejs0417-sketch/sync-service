import pytest

from phone_log import create_app
from phone_log.auth import _failures


@pytest.fixture
def app(tmp_path):
    database = tmp_path / "test.db"
    application = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": f"sqlite:///{database}",
            "INGEST_TOKEN": "test-token",
            "DASHBOARD_PASSWORD": "test-pass",
            "SECRET_KEY": "test-secret",
            "RETENTION_DAYS": 30,
            "NOMINATIM_ENABLED": False,
            "TIMEZONE": "Asia/Seoul",
            "SECURE_COOKIES": False,
        }
    )
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def _reset_login_limits():
    _failures.clear()
    yield
    _failures.clear()


@pytest.fixture
def token_header():
    return {"X-Ingest-Token": "test-token"}
