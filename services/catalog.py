import base64

from flask import Response, g

from . import delivery, rendering
from . import library as lib
from .common import (
    Problem,
    admin,
    body,
    db,
    field,
    now,
    one,
    require,
    rows,
    run,
    service,
    student,
    uid,
)
from .extract import parse
from .ordering import page_order

app = service("catalog")
lib.setup()
delivery.setup("catalog")
with db("catalog", True) as c:
    lib.initialize(c)


def audit(c, item, action, note=""):
    c.execute(
        "INSERT INTO events VALUES(?,?,?,?,?,?)",
        (now(), g.trace, g.user, item, action, note),
    )


def owned(c, key):
    d = one(
        c,
        "SELECT id,course,owner,title,kind,ext,ver,family,state,source,reason FROM docs WHERE id=?",
        key,
    )
    lib.membership(c, g.user, d["course"])
    require(
        d["owner"] == g.user
        or not d["owner"]
        and (g.role == "admin" or d["state"] == "live")
    )
    return d


@app.get("/courses")
def courses():
    with db("catalog") as c:
        return {
            "terms": lib.TERMS,
            "courses": rows(
                c,
                "SELECT k.* FROM courses k JOIN members m ON k.id=m.course WHERE user=? ORDER BY term DESC,seq,name",
                g.user,
            ),
            "docs": lib.valid(c, g.user),
        }


@app.post("/courses")
def add():
    student()
    data = body()
    name = field(data, "name", 40)
    term = data.get("term")
    key = uid()
    require(type(term) is int and 1 <= term <= 8, "学期错误", 400)
    with db("catalog", True) as c:
        require(
            not c.execute(
                "SELECT 1 FROM courses k JOIN members m ON m.course=k.id WHERE user=? AND name=? COLLATE NOCASE AND term=?",
                (g.user, name, term),
            ).fetchone(),
            "该学期已存在同名课程",
            409,
        )
        c.execute("INSERT INTO courses VALUES(?,?,?,99)", (key, name, term))
        c.execute("INSERT INTO members VALUES(?,?)", (g.user, key))
        audit(c, key, "course")
    return {"id": key}


@app.get("/read/<key>")
def read(key):
    with db("catalog", g.role == "admin") as c:
        d = owned(c, key)
        if d["state"] == "ready" and g.role == "admin":
            c.execute("INSERT OR REPLACE INTO previews VALUES(?,?)", (g.user, key))
        require(d["state"] == "live" or g.role == "admin" and d["state"] == "ready")
        return {
            **d,
            "rendering": bool(
                c.execute("SELECT 1 FROM rendering WHERE doc=?", (key,)).fetchone()
            ),
            "pages": page_order(
                rows(
                    c,
                    "SELECT p.id,loc,body,v.format AS visual,s.kind AS problem FROM pages p LEFT JOIN solutions s ON s.page=p.id LEFT JOIN visuals v ON v.page=p.id WHERE p.doc=? ORDER BY p.id",
                    key,
                ),
                d["ext"],
            ),
        }


@app.get("/solution/<key>/<int:page>")
def solution(key, page):
    with db("catalog") as c:
        d = owned(c, key)
        require(d["state"] == "live" or g.role == "admin" and d["state"] == "ready")
        require(d["kind"] in ("作业", "公开习题"), "资料类型错误", 404)
        return one(
            c,
            "SELECT s.answer,s.explanation FROM solutions s JOIN pages p ON s.page=p.id WHERE p.doc=? AND p.id=?",
            key,
            page,
        )


@app.get("/page/<key>/<int:page>/<size>")
def visual(key, page, size):
    require(size in ("full", "thumb"), "页图类型错误", 404)
    with db("catalog") as c:
        d = owned(c, key)
        require(d["state"] == "live" or g.role == "admin" and d["state"] == "ready")
        row = one(
            c,
            "SELECT v.image FROM pages p JOIN visuals v ON p.id=v.page WHERE p.doc=? AND p.id=?",
            key,
            page,
        )
    image = row["image"]
    if size == "thumb":
        image = rendering.thumbnail(image)
    return Response(image, mimetype="image/jpeg")


@app.get("/manage")
def manage():
    admin()
    with db("catalog") as c:
        return {
            "docs": lib.arrange(
                rows(
                    c,
                    """SELECT d.id,d.title,d.course,d.kind,d.family,d.ver,d.source,d.state,d.reason,o.chapter,o.part,
  (SELECT id FROM docs WHERE family=d.family AND state='live') AS current,
  (SELECT count(*) FROM attempts WHERE doc=d.id) AS tries FROM docs d LEFT JOIN lesson_order o ON o.family=d.family JOIN members m ON d.course=m.course
  WHERE m.user=? AND d.owner=''""",
                    g.user,
                ),
                lib.KINDS,
            )
        }


def process(key):
    with db("catalog", True) as c:
        d = owned(c, key)
        require(d["state"] in ("pending", "failed"), "该版本已有任务或已结束", 409)
        c.execute("UPDATE docs SET state='processing' WHERE id=?", (key,))
        f = one(c, "SELECT raw,ext FROM docs WHERE id=?", key)
        attempt = uid()
        c.execute(
            "INSERT INTO attempts VALUES(?,?,?,?)", (attempt, key, now(), "processing")
        )
    error = ""
    try:
        pages = parse(f["raw"], f["ext"])
    except Problem as e:
        error = e.message
    except Exception:
        error = "文件损坏或无法提取，请转换为文本型 PDF 后上传新版本。"
    with db("catalog", True) as c:
        d = owned(c, key)
        require(d["state"] == "processing", "任务已失效", 409)
        state = "failed" if error else ("live" if d["owner"] else "ready")
        if not error:
            lib.index(c, key, pages)
            if f["ext"] in ("pdf", "pptx"):
                c.execute("INSERT INTO rendering VALUES (?,?)", (key, f["raw"]))
        elif d["owner"]:
            c.execute("UPDATE docs SET state='withdrawn',raw=NULL WHERE id=?", (key,))
            c.execute("UPDATE attempts SET result='failed' WHERE id=?", (attempt,))
            audit(c, key, "failed", error)
            return {"id": key, "state": "failed", "reason": error}
        c.execute("UPDATE attempts SET result=? WHERE id=?", (state, attempt))
        c.execute(
            "UPDATE docs SET state=?,reason=?,raw=CASE WHEN ?='failed' THEN raw ELSE NULL END WHERE id=?",
            (state, error, state, key),
        )
        audit(c, key, state, error)
    return {"id": key, "state": state, "reason": error}


@app.post("/upload")
def upload():
    data = body()
    course = field(data, "course")
    title = field(data, "title", 90)
    kind = field(data, "kind")
    require(
        kind in lib.KINDS and (g.role != "admin" or kind != "笔记"), "资料分类错误", 400
    )
    source = field(data, "source", 240, g.role != "admin")
    ext = field(data, "ext", 6).lower()
    require(ext in ["txt", "md", "pdf", "pptx"], "不支持的格式", 400)
    try:
        raw = base64.b64decode(data["file"], validate=True)
    except (ValueError, TypeError, KeyError):
        raise Problem(400, "文件编码有误") from None
    require(len(raw) <= 20 * 1024**2, "文件超过 20 MB", 413)
    owner = "" if g.role == "admin" else g.user
    with db("catalog", True) as c:
        lib.membership(c, g.user, course)
        prior = c.execute(
            "SELECT family FROM docs WHERE course=? AND title=? AND kind=? AND owner=? AND state!='withdrawn'",
            (course, title, kind, owner),
        ).fetchone()
        if prior and not owner:
            import hashlib

            require(
                not c.execute(
                    "SELECT 1 FROM docs WHERE family=? AND checksum=? AND state IN ('live','ready','pending','processing')",
                    (prior[0], hashlib.sha256(raw).hexdigest()),
                ).fetchone(),
                "相同内容版本已存在",
                409,
            )
        require(not owner or not prior, "已有同名资料，请改名或删除旧文件", 409)
        key = lib.insert(
            c, course, title, kind, owner, prior[0] if prior else None, ext, raw, source
        )
        audit(c, key, "upload")
    return process(key)


@app.post("/change/<key>")
def change(key):
    data = body()
    act = field(data, "action")
    if act == "retry":
        admin()
        return process(key)
    with db("catalog", True) as c:
        d = owned(c, key)
        state = d["state"]
        if d["owner"]:
            require(act == "withdraw")
        else:
            admin()
        reason = field(data, "reason", 200, act == "publish" or bool(d["owner"]))
        if act == "publish":
            require(
                state == "ready"
                and data.get("preview") is True
                and c.execute(
                    "SELECT 1 FROM previews WHERE user=? AND doc=?", (g.user, key)
                ).fetchone(),
                "请先预览并确认授权",
                409,
            )
            prev = c.execute(
                "SELECT id FROM docs WHERE family=? AND state='live'", (d["family"],)
            ).fetchone()
            require(
                "expected" in data and data["expected"] == (prev[0] if prev else None),
                "已有其他人发布，请刷新",
                409,
            )
            if prev:
                c.execute("UPDATE docs SET state='stopped' WHERE id=?", (prev[0],))
                audit(c, prev[0], "replace")
            c.execute("UPDATE docs SET state='live' WHERE id=?", (key,))
        elif act == "stop":
            require(state == "live", "仅可停用已发布资料", 409)
            c.execute(
                "UPDATE docs SET state='stopped',reason=? WHERE id=?", (reason, key)
            )
        elif act == "withdraw":
            if state == "withdrawn":
                return {"ok": True}
            lib.remove(c, key)
            for target in ("qa", "study"):
                delivery.enqueue(c, target, key)
            c.execute(
                "UPDATE attempts SET result='withdrawn' WHERE doc=? AND result='processing'",
                (key,),
            )
        else:
            raise Problem(400, "操作无效")
        audit(c, key, act, reason)
    return {"ok": True}


@app.post("/search")
def search():
    student()
    data = body()
    with db("catalog") as c:
        return lib.search(c, g.user, field(data, "course"), field(data, "q", 1000))


@app.post("/internal/check")
def check():
    body()
    with db("catalog") as c:
        live = lib.valid(c, g.user)
        readable = rows(
            c,
            "SELECT d.id,d.state FROM docs d JOIN members m ON m.course=d.course WHERE m.user=? AND (owner='' OR owner=?) AND state IN ('live','stopped')",
            g.user,
            g.user,
        )
        return {
            "stamp": lib.stamp(live),
            "states": {d["id"]: d["state"] for d in readable},
        }


@app.get("/outline/<key>")
def outline(key):
    student()
    with db("catalog") as c:
        lib.membership(c, g.user, key)
        docs = [
            d
            for d in lib.valid(c, g.user)
            if d["course"] == key
            and d["kind"] in ("课件", "电子教材", "笔记", "公开习题")
        ]
        for d in docs:
            ps = rows(
                c,
                "SELECT p.id,p.loc,substr(p.body,1,1200) AS text,r.prompt,r.summary FROM pages p LEFT JOIN review_cards r ON r.page=p.id WHERE p.doc=? ORDER BY p.id",
                d["id"],
            )
            from .practice import outline

            d["outline"] = outline(
                [
                    p
                    for p in page_order(ps, d["ext"])
                    if d["kind"] != "公开习题" or p["prompt"]
                ]
            )
        return {"docs": [d for d in docs if d["outline"] or d["kind"] != "公开习题"]}


if __name__ == "__main__":
    with db("catalog", True) as c:
        c.execute("UPDATE attempts SET result='failed' WHERE result='processing'")
        c.execute(
            "UPDATE docs SET state='failed',reason='处理被中断，请重试' WHERE state IN ('processing','pending') AND owner=''"
        )
        c.execute(
            "UPDATE docs SET state='withdrawn',raw=NULL WHERE state IN ('processing','pending') AND owner!=''"
        )
    rendering.start()
    delivery.start(app)
    run(app)
