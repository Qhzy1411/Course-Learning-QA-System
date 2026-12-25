"""Only transport and infrastructure belong here. Each service owns its data."""

import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager, nullcontext
from pathlib import Path

import requests
from flask import Flask, Response, g, request
from waitress import serve
from werkzeug.exceptions import HTTPException

_local = threading.local()
# SQLite admits one writer at a time. Serialize short writes in-process so
# a burst of requests does not trigger SQLite's repeated busy sleeps.
_write_locks = {name: threading.Lock() for name in ("gateway", "qa")}
_serving = False

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("ATLAS_DATA", ROOT / "data"))
BASE = int(os.getenv("ATLAS_PORT", "8760"))
NAMES = ["gateway", "catalog", "qa", "study", "model"]
KEY = os.environ.get("ATLAS_SECRET", "")


def uid():
    return uuid.uuid4().hex


def now():
    return int(time.time())


def dumps(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True)


def digest(t):
    return hashlib.sha256(t.encode()).hexdigest()


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)


def require(ok, msg="没有访问权限", code=403):
    if not ok:
        raise Problem(code, msg)


def field(data, k, maximum=100, optional=False):
    v = data.get(k, "")
    require(
        isinstance(v, str) and (optional or v.strip()) and len(v) <= maximum,
        f"{k} 不能为空或超过 {maximum} 字",
        400,
    )
    return v.strip()


def body():
    obj = request.get_json(silent=True)
    require(isinstance(obj, dict), "需要 JSON 对象", 400)
    return obj


def student():
    require(g.role == "student")


def admin():
    require(g.role == "admin")


def connect(name):
    DATA.mkdir(exist_ok=True, parents=True)
    c = sqlite3.connect(DATA / (name + ".sqlite"), timeout=6, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA secure_delete=ON")
    return c


@contextmanager
def db(name, write=False):
    # Waitress owns a bounded set of threads. Reuse their connections only
    # between completed transactions, never across threads or nested calls.
    if not hasattr(_local, "idle"):
        _local.idle = {}
    c = _local.idle.pop(name, None) or connect(name)
    guard = _write_locks.get(name) if write and _serving else None
    try:
        with guard or nullcontext():
            try:
                c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield c
                c.commit()
            except BaseException:
                c.rollback()
                raise
    finally:
        if _serving and not c.in_transaction and name not in _local.idle:
            _local.idle[name] = c
        else:
            c.close()


def schema(name, sql):
    c = connect(name)
    c.executescript("PRAGMA journal_mode=WAL;" + sql)
    c.close()


def one(c, sql, *params):
    row = c.execute(sql, params).fetchone()
    require(row, "记录不存在", 404)
    return dict(row)


def rows(c, sql, *params):
    return [dict(x) for x in c.execute(sql, params)]


def service(name):
    app = Flask(name, static_folder=None)
    app.config.update(MAX_CONTENT_LENGTH=29 * 1024 * 1024)
    app.json.ensure_ascii = False

    @app.before_request
    def verify():
        g.trace = request.headers.get("X-Trace", "")[:32] or uid()
        if request.path == "/health" or name == "gateway":
            return
        require(
            KEY and secrets.compare_digest(request.headers.get("X-Service", ""), KEY)
        )
        g.user = request.headers.get("X-User", "")
        g.role = request.headers.get("X-Role", "")
        require(g.user and g.role in ["admin", "student"])

    @app.errorhandler(Exception)
    def problem(e):
        if isinstance(e, Problem):
            code, message = e.status, e.message
        elif isinstance(e, HTTPException):
            code, message = e.code, "请求格式或地址错误"
        elif isinstance(e, sqlite3.IntegrityError):
            code, message = 409, "名称或版本已存在"
        else:
            code, message = 500, "服务内部异常，请使用请求编号核查"
            app.logger.error("trace=%s type=%s", g.get("trace"), type(e).__name__)
        return {"error": message, "trace": g.get("trace")}, code

    @app.after_request
    def headers(r):
        r.headers["X-Trace"] = g.get("trace", "")
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        r.headers["Referrer-Policy"] = "no-referrer"
        return r

    @app.get("/health")
    def health():
        return {"service": name, "status": "up", **app.config.get("DETAILS", {})}

    return app


def run(app):
    global _serving
    _serving = True
    if len(KEY) < 32:
        raise RuntimeError("请使用 python start.py 或配置 ATLAS_SECRET")
    serve(
        app,
        host=os.getenv("ATLAS_BIND", "127.0.0.1"),
        port=BASE + NAMES.index(app.name),
        threads=18 if app.name != "model" else 3,
        # Allow a burst of students to wait in the socket backlog. Windows
        # select() supports at most 512 sockets in one dispatcher.
        connection_limit=504 if app.name == "gateway" else 100,
        # Keep the channel alive across the maximum 16s polling interval
        # plus the time a burst may spend waiting for its first response.
        channel_timeout=40 if app.name == "gateway" else 55,
        cleanup_interval=1,
        max_request_body_size=29 * 1024 * 1024,
    )


def address(name):
    return os.getenv(
        "ATLAS_URL_" + name.upper(), f"http://127.0.0.1:{BASE + NAMES.index(name)}"
    )


def call(name, path, data=None, timeout=4, method=None):
    headers = {"X-Service": KEY, "X-User": g.user, "X-Role": g.role, "X-Trace": g.trace}
    verb = method or ("POST" if data is not None else "GET")
    for attempt in range(2):
        try:
            if not hasattr(_local, "http"):
                _local.http = requests.Session()
                _local.http.trust_env = False
            # Pool sockets only. Identity is supplied afresh for every call.
            _local.http.cookies.clear()
            r = _local.http.request(
                verb,
                address(name) + path,
                headers=headers,
                json=data,
                timeout=(0.7, timeout),
                allow_redirects=False,
            )
            if (
                name == "catalog"
                and path.startswith("/page/")
                and r.ok
                and r.headers.get("Content-Type") == "image/jpeg"
            ):
                return Response(r.content, mimetype="image/jpeg")
            reply = r.json()
            if not r.ok:
                raise Problem(r.status_code, reply.get("error", "服务请求失败"))
            return reply
        except requests.ConnectTimeout:
            raise Problem(503, "服务无法连接") from None
        except requests.Timeout:
            raise Problem(504, "服务等待超时") from None
        except (requests.RequestException, ValueError):
            if verb != "GET" or attempt:
                raise Problem(503, "服务暂不可用") from None
            time.sleep(0.05)
