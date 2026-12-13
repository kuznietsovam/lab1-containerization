"""REST API (Flask blueprint) + dashboard."""
import re
import time

from flask import Blueprint, current_app, jsonify, request, send_from_directory

from . import db
from .config import VERSION

bp = Blueprint("api", __name__)
URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.IGNORECASE)


def _err(msg: str, code: int):
    return jsonify({"error": msg}), code


def _store():
    return current_app.extensions["store"]


@bp.get("/")
def dashboard():
    return send_from_directory(current_app.static_folder, "index.html")


@bp.get("/healthz")
def healthz():
    try:
        _store().ping()
    except Exception as exc:
        return jsonify({"status": "down", "db": _store().driver, "error": str(exc)[:200]}), 503
    return jsonify({"status": "ok", "db": _store().driver, "version": VERSION})


@bp.get("/api/targets")
def list_targets():
    return jsonify(_store().list_targets())


def _validate(body: dict):
    name = str(body.get("name", "")).strip()
    url = str(body.get("url", "")).strip()
    interval = body.get("interval_sec") or 10
    if not name or len(name) > 100:
        return None, "name is required (max 100 chars)"
    if not URL_RE.match(url) or len(url) > 500:
        return None, "url must be a valid http:// or https:// address"
    if not isinstance(interval, int) or isinstance(interval, bool) or not 2 <= interval <= 3600:
        return None, "interval_sec must be within 2..3600"
    return (name, url, interval), None


@bp.post("/api/targets")
def create_target():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return _err("invalid JSON body", 400)
    values, msg = _validate(body)
    if msg:
        return _err(msg, 400)
    try:
        return jsonify(_store().create_target(*values)), 201
    except db.Duplicate:
        return _err("a target with this name already exists", 409)


@bp.get("/api/targets/<int:target_id>")
def get_target(target_id):
    try:
        return jsonify(_store().get_target(target_id))
    except db.NotFound:
        return _err("target not found", 404)


@bp.delete("/api/targets/<int:target_id>")
def delete_target(target_id):
    try:
        _store().delete_target(target_id)
    except db.NotFound:
        return _err("target not found", 404)
    return "", 204


@bp.get("/api/targets/<int:target_id>/checks")
def checks(target_id):
    limit = request.args.get("limit", default=20, type=int)
    if not 0 < limit <= 500:
        limit = 20
    try:
        _store().get_target(target_id)
    except db.NotFound:
        return _err("target not found", 404)
    return jsonify(_store().last_checks(target_id, limit))


@bp.post("/api/targets/<int:target_id>/check")
def check_now(target_id):
    try:
        target = _store().get_target(target_id)
    except db.NotFound:
        return _err("target not found", 404)
    return jsonify(current_app.extensions["checker"].check_now(target))


@bp.get("/api/summary")
def summary():
    return jsonify(_store().summaries(20))


def register_access_log(app):
    @app.before_request
    def _start():
        request.environ["uw.start"] = time.monotonic()

    @app.after_request
    def _log(resp):
        if request.path != "/healthz":  # health probes would flood the log
            app.extensions["log"].info("http", fields={
                "method": request.method, "path": request.path, "status": resp.status_code,
                "ms": int((time.monotonic() - request.environ.get("uw.start", time.monotonic())) * 1000),
                "remote": request.remote_addr})
        return resp
