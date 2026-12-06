import hmac
from time import monotonic

from flask import request

_failures = {}
TOKEN_KEYS = ("token", "ingest_token", "access_token")


def secrets_equal(got, expected):
    if not expected or got is None:
        return False
    left = str(got).encode()
    right = str(expected).encode()
    if len(left) != len(right):
        return False
    return hmac.compare_digest(left, right)


def extract_token(request, data=None):
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
        if token:
            return token
    for name in ("X-Ingest-Token", "X-Api-Key"):
        value = request.headers.get(name)
        if value and value.strip():
            return value.strip()
    for name in TOKEN_KEYS:
        value = request.args.get(name)
        if value and str(value).strip():
            return str(value).strip()
    if request.mimetype in {"application/x-www-form-urlencoded", "multipart/form-data"}:
        for name in TOKEN_KEYS:
            value = request.form.get(name)
            if value and str(value).strip():
                return str(value).strip()
    if isinstance(data, dict):
        folded = {str(key).lower(): value for key, value in data.items()}
        for name in TOKEN_KEYS:
            if name in folded and folded[name] is not None:
                text = str(folded[name]).strip()
                if text:
                    return text
    return ""


def client_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "?"


def login_blocked(ip, limit=8, window=600):
    now = monotonic()
    recent = [stamp for stamp in _failures.get(ip, []) if now - stamp < window]
    _failures[ip] = recent
    return len(recent) >= limit


def note_login_failure(ip):
    _failures.setdefault(ip, []).append(monotonic())


def clear_login_failures(ip):
    _failures.pop(ip, None)
