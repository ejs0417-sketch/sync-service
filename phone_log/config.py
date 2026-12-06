import os
import secrets
from pathlib import Path


def as_bool(value, default=False):
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def parse_retention(value):
    if value is None or str(value).strip() == "":
        return 90
    try:
        return max(0, int(str(value).strip()))
    except ValueError:
        return 90


def load_dotenv():
    path = Path(".env")
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, raw = line.split("=", 1)
        os.environ.setdefault(key.strip(), raw.strip().strip('"').strip("'"))


def resolve_secret(value, testing):
    if value:
        return value
    if testing:
        return "testing-secret"
    path = Path("data/secret_key")
    try:
        if path.is_file():
            found = path.read_text(encoding="utf-8").strip()
            if found:
                return found
        path.parent.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_urlsafe(32)
        path.write_text(generated, encoding="utf-8")
        os.chmod(path, 0o600)
        return generated
    except OSError:
        return secrets.token_urlsafe(32)


def build_settings(test_config=None):
    testing = bool(test_config and test_config.get("TESTING"))
    if test_config is None:
        load_dotenv()

    def pick(name, default=None):
        if test_config and name in test_config:
            return test_config[name]
        if name in os.environ:
            return os.environ[name]
        return default

    database_url = pick("DATABASE_URL") or "sqlite:///data/phone_log.db"
    secure_default = as_bool(os.environ.get("RENDER"), False) and not testing
    return {
        "DATABASE_URL": str(database_url),
        "INGEST_TOKEN": str(pick("INGEST_TOKEN") or "").strip(),
        "DASHBOARD_PASSWORD": str(pick("DASHBOARD_PASSWORD") or ""),
        "SECRET_KEY": resolve_secret(str(pick("SECRET_KEY") or ""), testing),
        "RETENTION_DAYS": parse_retention(pick("RETENTION_DAYS")),
        "TIMEZONE": str(pick("TIMEZONE") or "Asia/Seoul"),
        "NOMINATIM_ENABLED": as_bool(pick("NOMINATIM_ENABLED"), True),
        "NOMINATIM_USER_AGENT": str(
            pick("NOMINATIM_USER_AGENT") or "PhoneLog/1.0 (personal self-hosted phone log)"
        ),
        "SECURE_COOKIES": as_bool(pick("SECURE_COOKIES"), secure_default),
    }
