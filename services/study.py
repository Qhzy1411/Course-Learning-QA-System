import json

from flask import g

from .common import (
    admin,
    body,
    call,
    db,
    dumps,
    field,
    now,
    one,
    require,
    rows,
    run,
    schema,
    service,
    student,
    uid,
)
from .practice import make
from .learning import bp

app = service("study")
app.register_blueprint(bp)
schema(
    "study",
    """
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,task TEXT,user TEXT,docids TEXT,answers TEXT,grades TEXT,created INT,token TEXT,UNIQUE(user,token));
CREATE TABLE IF NOT EXISTS feedback(id TEXT PRIMARY KEY,task TEXT,user TEXT,course TEXT,doc TEXT,page INTEGER,comment TEXT,status TEXT,reply TEXT,updated INT,UNIQUE(task,page,user));
""",
)


def task(key):
    return call("qa", "/task/" + key)


@app.get("/quiz/<key>")
def quiz(key):
    student()
    return {
        "items": [
            {k: v for k, v in item.items() if k not in ("answer", "page")}
            for item in make(task(key))
        ]
    }


def result(qs, r):
    return {
        "id": r["id"],
        "grades": json.loads(r["grades"]),
        "answers": json.loads(r["answers"]),
        "items": qs,
    }


@app.post("/quiz/<key>")
def submit(key):
    student()
    data = body()
    token = field(data, "key")
    t = task(key)
    qs = make(t)
    a = data.get("answers")
    require(
        isinstance(a, list)
        and len(a) == len(qs)
        and all(isinstance(x, str) and len(x) <= 1000 for x in a),
        "答案格式不正确",
        400,
    )
    grades = [
        "跳过"
        if not x.strip()
        else (
            "待自评"
            if i >= 2
            else "掌握"
            if x.strip().casefold() == qs[i]["answer"].casefold()
            else "复习"
        )
        for i, x in enumerate(a)
    ]
    with db("study", True) as c:
        c.execute(
            "INSERT OR IGNORE INTO runs VALUES(?,?,?,?,?,?,?,?)",
            (
                uid(),
                key,
                g.user,
                dumps([r["id"] for r in t["refs"]]),
                dumps(a),
                dumps(grades),
                now(),
                token,
            ),
        )
        r = one(c, "SELECT * FROM runs WHERE user=? AND token=?", g.user, token)
        require(r["task"] == key and r["answers"] == dumps(a), "提交键冲突", 409)
    return result(qs, r)


@app.post("/grade/<key>")
def grade(key):
    student()
    data = body()
    i = data.get("index")
    v = data.get("grade")
    require(
        type(i) is int and 2 <= i < 5 and v in ["掌握", "复习"], "自评选项错误", 400
    )
    with db("study") as c:
        r = one(c, "SELECT * FROM runs WHERE id=? AND user=?", key, g.user)
    qs = make(task(r["task"]))
    with db("study", True) as c:
        r = one(c, "SELECT * FROM runs WHERE id=? AND user=?", key, g.user)
        grades = json.loads(r["grades"])
        require(grades[i] != "跳过", "跳过的题目不能计为答对", 409)
        grades[i] = v
        r["grades"] = dumps(grades)
        c.execute("UPDATE runs SET grades=? WHERE id=?", (r["grades"], key))
    return result(qs, r)


@app.get("/guide/<course>")
def guide(course):
    from .learning import overview

    student()
    progress, items = overview(course, with_questions=True)
    signals = [dict(kind="我的问答", text=t["question"][:230]) for t in items]
    signals.extend(
        dict(kind="错题", text=m["title"][:230]) for m in progress["mistakes"][:40]
    )
    sections = call(
        "catalog", "/internal/outline/" + course, {"signals": signals}, timeout=15
    )["docs"]
    current = call("catalog", "/internal/check", {})
    require(course in current["courses"], "课程不存在", 404)
    live = {key for key, state in current["states"].items() if state == "live"}
    require(
        all(s["id"] in live for s in sections)
        and all(r["id"] in live for t in items for r in t["refs"])
        and all(m["doc"] in live for m in progress["mistakes"]),
        "资料已更新，请重新打开讲义",
        409,
    )
    active = {r["id"] for t in items for r in t["refs"]} | {
        m["doc"] for m in progress["mistakes"]
    }
    return {
        "sections": [s for s in sections if s["outline"] or s["id"] in active],
        "items": items,
        "progress": progress,
    }


@app.post("/feedback/<key>")
def feedback(key):
    student()
    data = body()
    t = task(key)
    ref = next(
        (r for r in t["refs"] if r["page"] == data.get("page") and not r["owner"]), None
    )
    require(ref)
    with db("study", True) as c:
        c.execute(
            "INSERT INTO feedback VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(task,page,user) DO UPDATE SET comment=excluded.comment,status=excluded.status,reply=excluded.reply,updated=excluded.updated WHERE comment<>excluded.comment",
            (
                uid(),
                key,
                g.user,
                ref["course"],
                ref["id"],
                ref["page"],
                field(data, "comment", 500),
                "待处理",
                "",
                now(),
            ),
        )
        return one(
            c,
            "SELECT id,status FROM feedback WHERE user=? AND task=? AND page=?",
            g.user,
            key,
            ref["page"],
        )


@app.get("/feedback")
def inbox():
    if g.role == "admin":
        scope = {
            d["id"]
            for d in call("catalog", "/manage")["docs"]
            if d["state"] != "withdrawn"
        }
        with db("study") as c:
            items = [
                t
                for t in rows(
                    c,
                    "SELECT id,task,course,doc,page,comment,status,reply,updated FROM feedback ORDER BY updated DESC",
                )
                if t["doc"] in scope
            ]
    else:
        scope = call("catalog", "/internal/check", {})["states"]
        with db("study") as c:
            items = [
                t
                for t in rows(
                    c,
                    "SELECT id,task,course,doc,page,comment,status,reply,updated FROM feedback WHERE user=? ORDER BY updated DESC",
                    g.user,
                )
                if t["doc"] in scope
            ]
    if items:
        active = set(
            call("qa", "/internal/visible", {"tasks": [f["task"] for f in items]})[
                "tasks"
            ]
        )
        items = [f for f in items if f["task"] in active]
        if g.role == "admin":
            for f in items:
                f.pop("task")
    return {"items": items}


@app.post("/resolve/<key>")
def resolve(key):
    admin()
    data = body()
    require(any(f["id"] == key for f in inbox()["items"]))
    state = field(data, "status")
    require(
        state in ["已修正", "保留并说明理由", "待资料负责人确认"], "处理结果无效", 400
    )
    with db("study", True) as c:
        c.execute(
            "UPDATE feedback SET status=?,reply=?,updated=? WHERE id=?",
            (state, field(data, "reply", 500), now(), key),
        )
    return {"ok": True}


@app.post("/internal/purge")
def purge():
    data = body()
    with db("study", True) as c:
        if "doc" in data:
            key = field(data, "doc")
            c.execute(
                "DELETE FROM runs WHERE EXISTS(SELECT 1 FROM json_each(runs.docids) WHERE value=?)",
                (key,),
            )
            c.execute("DELETE FROM feedback WHERE doc=?", (key,))
            c.execute("DELETE FROM work_events WHERE doc=?", (key,))
        else:
            key = field(data, "task")
            c.execute("DELETE FROM runs WHERE task=? AND user=?", (key, g.user))
            c.execute("DELETE FROM feedback WHERE task=? AND user=?", (key, g.user))
    return {"ok": True}


if __name__ == "__main__":
    from .demo import register

    register(app, "study")
    run(app)
