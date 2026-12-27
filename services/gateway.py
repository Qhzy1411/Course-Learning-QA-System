import os
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

from flask import g, jsonify, request, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash

from .common import (
    ROOT,
    body,
    call,
    db,
    digest,
    field,
    now,
    require,
    run,
    schema,
    service,
    uid,
)

app = service("gateway")
key = os.environ.pop("ATLAS_COURSE_KEY", "").strip().lower()
login_digest = digest(key) if key else os.environ.get("ATLAS_LOGIN_DIGEST", "")
del key
demo_mode = os.getenv("ATLAS_DEMO_LOGIN")
demo_login = demo_mode in ("team", "public")
if demo_login and os.getenv("ATLAS_BIND", "127.0.0.1") != "127.0.0.1":
    raise RuntimeError("演示登录仅允许绑定 127.0.0.1")
app.config["DETAILS"] = {
    "protected": bool(login_digest) or demo_mode == "team",
    "demoLogin": demo_login,
}
schema(
    "gateway",
    """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, role TEXT, password TEXT);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user TEXT, expires INT);
CREATE TABLE IF NOT EXISTS audit(time INT,trace TEXT,actor TEXT,operation TEXT,result INT);
""",
)
with db("gateway", True) as c:
    c.execute("DELETE FROM sessions")
    for user in ["student", "peer", "admin"]:
        if demo_login:
            password = "123456"
        else:
            password = os.environ.get("ATLAS_" + user.upper() + "_PASSWORD", "")
            if not 12 <= len(password) <= 128 or password != password.strip():
                raise RuntimeError(f"请为 {user} 配置 12 至 128 位的本地密码")
        previous = c.execute(
            "SELECT password FROM users WHERE id=?", (user,)
        ).fetchone()
        if not previous or not check_password_hash(previous[0], password):
            c.execute("DELETE FROM sessions WHERE user=?", (user,))
            c.execute(
                "INSERT OR REPLACE INTO users VALUES(?,?,?)",
                (
                    user,
                    "admin" if user == "admin" else "student",
                    generate_password_hash(password),
                ),
            )
lock = threading.Lock()
# Independent account budgets avoid a classroom sharing one login allowance.
recent = {}
password_slots = threading.BoundedSemaphore(6)


def reserve_login(user):
    stamp = time.monotonic()
    with lock:
        for name in list(recent):
            if recent[name][-1] <= stamp - 60:
                del recent[name]
        require(user in recent or len(recent) < 4096, "登录繁忙，请稍后重试", 429)
        times = recent.setdefault(user, [])
        times[:] = [t for t in times if stamp - t < 60]
        require(len(times) < 25, "该账号登录过于频繁，请稍后重试", 429)
        times.append(stamp)


@app.before_request
def session():
    g.trace = uid()
    if not request.path.startswith("/api/"):
        return
    origin = request.headers.get("Origin")
    require(not origin or urlsplit(origin).netloc == request.host)
    if request.method != "GET":
        require(request.is_json, "请使用 JSON 提交", 415)
    if request.path == "/api/login":
        return
    with db("gateway") as c:
        user = c.execute(
            "SELECT id,role FROM users JOIN sessions ON user=id WHERE token=? AND expires>?",
            (digest(request.cookies.get("atlas", "")), now()),
        ).fetchone()
        require(user, "请先登录", 401)
        g.user, g.role = user
        require(
            request.headers.get("X-Active-Account", g.user) == g.user,
            "当前账号已切换",
            401,
        )


@app.after_request
def log_response(r):
    if request.path.startswith("/api/") and (
        request.method != "GET" or r.status_code >= 400
    ):
        with db("gateway", True) as c:
            c.execute(
                "INSERT INTO audit VALUES(?,?,?,?,?)",
                (
                    now(),
                    g.trace,
                    g.get("user", "-"),
                    request.url_rule.rule
                    if request.url_rule and request.path.count("/") < 3
                    else request.path[:120]
                    if re.fullmatch(r"/api/[a-z0-9/-]+", request.path)
                    else "unknown",
                    r.status_code,
                ),
            )
    return r


@app.post("/api/login")
def login():
    data = body()
    account = field(data, "user", 30)
    reserve_login(account)
    if login_digest:
        provided = data.get("course_key")
        require(
            isinstance(provided, str)
            and len(provided) <= 128
            and secrets.compare_digest(login_digest, digest(provided.strip().lower())),
            "请输入正确的组内课程密钥",
            401,
        )
    with db("gateway") as c:
        u = c.execute("SELECT * FROM users WHERE id=?", (account,)).fetchone()
    with password_slots:
        require(
            u and check_password_hash(u["password"], field(data, "password", 128)),
            "账号或密码有误",
            401,
        )
    token = secrets.token_urlsafe(32)
    g.user = u["id"]
    with db("gateway", True) as c:
        c.execute(
            "DELETE FROM sessions WHERE expires<=? OR token=?",
            (now(), digest(request.cookies.get("atlas", ""))),
        )
        c.execute(
            "INSERT INTO sessions VALUES(?,?,?)", (digest(token), g.user, now() + 28800)
        )
    r = jsonify(user=g.user, role=u["role"])
    r.set_cookie("atlas", token, httponly=True, samesite="Strict", max_age=28800)
    return r


@app.post("/api/logout")
def logout():
    with db("gateway", True) as c:
        c.execute(
            "DELETE FROM sessions WHERE token=?",
            (digest(request.cookies.get("atlas", "")),),
        )
    r = jsonify(ok=True)
    r.delete_cookie("atlas")
    return r


@app.get("/api/me")
def me():
    return {"user": g.user, "role": g.role}


@app.route("/api/<name>/<path:path>", methods=["GET", "POST"])
def forward(name, path):
    require(
        name in ("catalog", "qa", "study")
        and re.fullmatch("[a-z0-9/-]+", path)
        and not path.startswith(("internal", "/")),
        "接口不存在",
        404,
    )
    return call(
        name, "/" + path, body() if request.method == "POST" else None, timeout=35
    )


@app.get("/")
@app.get("/<path:file>")
def web(file="index.html"):
    return send_from_directory(ROOT / "web", file)


if __name__ == "__main__":
    run(app)
