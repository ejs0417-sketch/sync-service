from datetime import timedelta

from flask import Flask

from phone_log.config import build_settings
from phone_log.db import init_database
from phone_log.retention import run_purge, start_retention
from phone_log.routes import register_routes


def create_app(test_config=None):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    settings = build_settings(test_config)
    app.config.update(
        SECRET_KEY=settings["SECRET_KEY"],
        TESTING=bool(test_config and test_config.get("TESTING")),
        SETTINGS=settings,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=bool(settings["SECURE_COOKIES"]),
        SESSION_REFRESH_EACH_REQUEST=True,
        PERMANENT_SESSION_LIFETIME=timedelta(days=365),
        MAX_CONTENT_LENGTH=1_000_000,
    )
    app.json.ensure_ascii = False
    app.url_map.strict_slashes = False
    init_database(app, settings["DATABASE_URL"])
    register_routes(app)
    if not app.testing:
        try:
            with app.app_context():
                run_purge(app)
        except Exception:
            app.logger.exception("startup purge failed")
        start_retention(app)
    return app
