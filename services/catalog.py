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


def personal_courses(c):
    # Creation events also identify courses added before deletion was available.
    if g.role != "student":
        return set()
    return {
        r[0]
        for r in c.execute(
            """
        SELECT m.course FROM members m
        JOIN events e ON e.doc=m.course AND e.actor=m.user AND e.action='course'
        WHERE m.user=?
        AND NOT EXISTS (SELECT 1 FROM members other WHERE other.course=m.course AND other.user<>m.user)
        AND NOT EXISTS (SELECT 1 FROM docs d WHERE d.course=m.course AND d.owner<>m.user)
    """,
            (g.user,),
        )
    }


@app.get("/courses")
def courses():
    with db("catalog") as c:
        personal = personal_courses(c)
        items = rows(
            c,
            "SELECT k.* FROM courses k JOIN members m ON k.id=m.course WHERE user=? ORDER BY term DESC,seq,name",
            g.user,
        )
        for item in items:
            item["can_delete"] = item["id"] in personal
        return {
            "terms": lib.TERMS,
            "courses": items,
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


@app.post("/courses/<key>/delete")
def delete_course(key):
    student()
    data = body()
    require(data.get("confirm") is True, "请先确认删除课程", 400)
    with db("catalog", True) as c:
        lib.membership(c, g.user, key)
        require(key in personal_courses(c), "只能删除自己添加的个人课程")
        documents = rows(c, "SELECT id,state FROM docs WHERE course=? ORDER BY id", key)
        current = [d["id"] for d in documents if d["state"] == "live"]
        require(
            data.get("expected") == current
            and all(d["state"] in ("live", "withdrawn") for d in documents),
            "课程资料发生变化，请刷新后重新确认",
            409,
        )
        for d in documents:
            doc = d["id"]
            lib.remove(c, doc)
            c.execute("DELETE FROM attempts WHERE doc=?", (doc,))
            c.execute("DELETE FROM previews WHERE doc=?", (doc,))
            # References in other courses must expire as well.
            for target in ("qa", "study"):
                delivery.enqueue(c, target, doc)
        c.execute(
            "DELETE FROM lesson_order WHERE family IN (SELECT family FROM docs WHERE course=?)",
            (key,),
        )
        c.execute("DELETE FROM docs WHERE course=?", (key,))
        c.execute("DELETE FROM members WHERE course=?", (key,))
        c.execute("DELETE FROM courses WHERE id=?", (key,))
        delivery.enqueue(c, "qa", "course:" + key)
        audit(c, key, "delete_course")
    return {"ok": True}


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
                    "SELECT p.id,loc,body,v.format AS visual,s.kind AS problem,CASE WHEN EXISTS(SELECT 1 FROM docs note_doc WHERE note_doc.id=p.doc AND note_doc.source='知行 · 自编概念与应用练习') THEN r.summary END AS concept_note FROM pages p LEFT JOIN review_cards r ON r.page=p.id LEFT JOIN solutions s ON s.page=p.id LEFT JOIN visuals v ON v.page=p.id WHERE p.doc=? ORDER BY p.id",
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
                    """SELECT d.id,d.title,d.course,d.kind,d.family,d.ver,d.source,d.state,d.reason,d.ext,d.created,o.chapter,o.part,
  (SELECT id FROM docs WHERE family=d.family AND state='live') AS current,
  (SELECT count(*) FROM teaching_focus f JOIN pages p ON p.id=f.page WHERE p.doc=d.id) AS focus_count,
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


@app.get("/graph/<course>")
def graph(course):
    from .concepts import graph as build

    with db("catalog") as c:
        current = lib.membership(c, g.user, course)
        return build(c, lib.valid(c, g.user), course, current["term"])


@app.get("/internal/practice/<course>")
def course_work(course):
    with db("catalog") as c:
        lib.membership(c, g.user, course)
        return {
            "items": rows(
                c,
                """SELECT d.id,d.title,d.ver,p.id page,p.loc,p.body,s.answer,s.explanation
            FROM docs d JOIN pages p ON p.doc=d.id JOIN solutions s ON s.page=p.id
            WHERE d.owner='' AND d.state='live' AND d.course=? AND d.kind IN ('作业','公开习题')
            ORDER BY d.id,p.id""",
                course,
            )
        }


@app.post("/search")
def search():
    student()
    data = body()
    with db("catalog") as c:
        return lib.search(
            c, g.user, field(data, "course"), field(data, "q", 1000), reuse=True
        )


@app.post("/internal/check")
def check():
    body()
    with db("catalog") as c:
        # The same transaction already selects every accessible live or
        # stopped version. No need to load lesson titles or count exercises.
        readable = rows(
            c,
            "SELECT d.id,d.state FROM docs d JOIN members m ON m.course=d.course WHERE m.user=? AND (owner='' OR owner=?) AND state IN ('live','stopped')",
            g.user,
            g.user,
        )
        return {
            "stamp": lib.stamp(d for d in readable if d["state"] == "live"),
            "courses": [
                row[0]
                for row in c.execute(
                    "SELECT course FROM members WHERE user=?", (g.user,)
                )
            ],
            "states": {d["id"]: d["state"] for d in readable},
        }


@app.route("/focus/<key>", methods=["GET", "POST"])
def focus(key):
    from flask import request

    admin()
    write = request.method == "POST"
    with db("catalog", write) as c:
        d = owned(c, key)
        require(
            not d["owner"] and d["state"] == "live",
            "请在当前发布的共享资料中划重点",
            409,
        )
        if not write:
            pages = rows(
                c,
                """SELECT p.id,p.loc,substr(p.body,1,380) AS excerpt,r.prompt,r.summary,
                f.prompt AS focus,f.summary AS explanation,f.sample FROM pages p
                LEFT JOIN review_cards r ON r.page=p.id LEFT JOIN teaching_focus f ON f.page=p.id
                WHERE p.doc=? ORDER BY p.id""",
                key,
            )
            return dict(
                title=d["title"], ver=d["ver"], pages=page_order(pages, d["ext"])
            )
        data = body()
        page = data.get("page")
        require(
            type(page) is int
            and c.execute(
                "SELECT 1 FROM pages WHERE doc=? AND id=?", (key, page)
            ).fetchone(),
            "请选择本版本中的页面",
            400,
        )
        if data.get("action") == "remove":
            c.execute("DELETE FROM teaching_focus WHERE page=?", (page,))
            audit(c, key, "remove_focus", str(page))
        else:
            require(data.get("action") == "save", "请选择操作", 400)
            prompt = field(data, "prompt", 180).strip()
            summary = field(data, "summary", 2000).strip()
            require(prompt and summary, "请填写问题和讲解", 400)
            c.execute(
                "INSERT OR REPLACE INTO teaching_focus VALUES(?,?,?,?,?,?)",
                (page, prompt, summary, g.user, now(), 0),
            )
            audit(c, key, "save_focus", str(page))
        return {"ok": True}


@app.get("/outline/<key>")
@app.post("/internal/outline/<key>")
def outline(key):
    from flask import request
    from .revision import select_cards

    student()
    signals = body()["signals"] if request.method == "POST" else []
    with db("catalog") as c:
        lib.membership(c, g.user, key)
        docs = []
        for d in lib.valid(c, g.user):
            if d["course"] != key:
                continue
            pages = rows(
                c,
                """SELECT p.id,p.loc,CASE WHEN ? THEN substr(p.body,1,2400) END AS text,
              r.prompt,r.summary,f.prompt AS focus,f.summary AS explanation,f.sample
              FROM pages p LEFT JOIN review_cards r ON r.page=p.id
              LEFT JOIN teaching_focus f ON f.page=p.id
              WHERE p.doc=? AND (? OR f.page IS NOT NULL OR r.page IS NOT NULL)
              ORDER BY p.id""",
                d["kind"] == "笔记",
                d["id"],
                d["kind"] == "笔记",
            )
            docs.append((d, page_order(pages, d["ext"])))
    return {"docs": select_cards(docs, signals)}


if __name__ == "__main__":
    with db("catalog", True) as c:
        c.execute("UPDATE attempts SET result='failed' WHERE result='processing'")
        c.execute(
            "UPDATE docs SET state='failed',reason='处理被中断，请重试' WHERE state IN ('processing','pending') AND owner=''"
        )
        c.execute(
            "UPDATE docs SET state='withdrawn',raw=NULL WHERE state IN ('processing','pending') AND owner!=''"
        )
    from .demo import register

    register(app, "catalog")
    from . import semantic

    semantic.start()
    rendering.start()
    delivery.start(app)
    run(app)
