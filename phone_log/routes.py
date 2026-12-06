from flask import current_app, jsonify, redirect, render_template, request, session, url_for

from phone_log.auth import (
    clear_login_failures,
    client_ip,
    extract_token,
    login_blocked,
    note_login_failure,
    secrets_equal,
)
from phone_log.db import session_scope
from phone_log.parsing import payload_from_request, split_payload
from phone_log.store import store_call, store_location, store_notification, store_screen
from phone_log.summary import build_summary


def register_routes(app):
    @app.after_request
    def harden(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    def health():
        return jsonify(ok=True)

    @app.get("/login")
    def login_page():
        if session.get("ok"):
            return redirect(url_for("dashboard"))
        configured = bool(current_app.config["SETTINGS"]["DASHBOARD_PASSWORD"])
        return render_template("login.html", error=None, configured=configured)

    @app.post("/login")
    def login_post():
        settings = current_app.config["SETTINGS"]
        password = settings["DASHBOARD_PASSWORD"]
        if not password:
            return (
                render_template(
                    "login.html",
                    error="서버에 DASHBOARD_PASSWORD가 설정되지 않았습니다.",
                    configured=False,
                ),
                503,
            )
        ip = client_ip()
        if login_blocked(ip):
            return (
                render_template(
                    "login.html",
                    error="시도가 너무 많습니다. 잠시 뒤에 다시 입력하세요.",
                    configured=True,
                ),
                429,
            )
        if not secrets_equal(request.form.get("password") or "", password):
            note_login_failure(ip)
            return (
                render_template("login.html", error="비밀번호가 맞지 않습니다.", configured=True),
                401,
            )
        clear_login_failures(ip)
        session.clear()
        session["ok"] = True
        session.permanent = True
        return redirect(url_for("dashboard"))

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login_page"))

    @app.get("/")
    def dashboard():
        if not session.get("ok"):
            return redirect(url_for("login_page"))
        return render_template("dashboard.html")

    @app.get("/api/summary")
    def summary():
        if not session.get("ok"):
            return jsonify(ok=False, error="unauthorized"), 401
        with session_scope() as db:
            payload = build_summary(db, current_app.config["SETTINGS"], request.args)
        return jsonify(payload)

    @app.route("/api/ping", methods=["GET", "POST"])
    def ping():
        failure = _auth_failure()
        if failure:
            return failure
        return jsonify(ok=True, service="phone-log")

    @app.post("/api/notifications")
    def notifications():
        return _ingest(store_notification, "notification")

    @app.post("/api/locations")
    def locations():
        return _ingest(store_location, "location")

    @app.post("/api/calls")
    def calls():
        return _ingest(store_call, "call")

    @app.post("/api/screen")
    def screen_events():
        return _ingest(store_screen, "screen")

    @app.errorhandler(404)
    def not_found(_err):
        if request.path.startswith("/api/"):
            return jsonify(ok=False, error="not_found"), 404
        return "찾을 수 없습니다.", 404

    @app.errorhandler(413)
    def too_large(_err):
        return jsonify(ok=False, error="too_large"), 413


def _auth_failure():
    settings = current_app.config["SETTINGS"]
    if not settings["INGEST_TOKEN"]:
        return jsonify(ok=False, error="not_configured"), 503
    token = extract_token(request, None)
    if not secrets_equal(token, settings["INGEST_TOKEN"]):
        return jsonify(ok=False, error="unauthorized"), 401
    return None


def _ingest(store, kind):
    settings = current_app.config["SETTINGS"]
    data, err = payload_from_request(request)
    token = extract_token(request, data if isinstance(data, dict) else None)
    if not settings["INGEST_TOKEN"]:
        return jsonify(ok=False, error="not_configured"), 503
    if not secrets_equal(token, settings["INGEST_TOKEN"]):
        return jsonify(ok=False, error="unauthorized"), 401
    if err:
        return jsonify(ok=False, error=err), 400
    rows, batch, truncated = split_payload(data if data is not None else {})
    with session_scope() as db:
        ids = []
        inserted = 0
        skipped = 0
        for row in rows:
            row_id, created = store(db, row, settings)
            ids.append(row_id)
            if created:
                inserted += 1
            else:
                skipped += 1
    current_app.logger.info("ingested %s inserted=%s skipped=%s", kind, inserted, skipped)
    if not batch:
        return jsonify(ok=True, id=ids[0] if ids else None), 201
    payload = {"ok": True, "ids": ids, "inserted": inserted, "skipped": skipped}
    if truncated:
        payload["truncated"] = True
    return jsonify(payload), 201
