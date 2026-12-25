"""Idempotent question orchestration and per-read source validation."""

import json
import os
import re
import threading
import time

from flask import g

from . import delivery
from .recent import RecentResults
from .common import (
    Problem,
    body,
    call,
    db,
    digest,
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

app = service("qa")
schema(
    "qa",
    """
CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, user TEXT, course TEXT, request_key TEXT,
 fingerprint TEXT, question TEXT, mode TEXT, parent TEXT, started INT, state TEXT,
 answer TEXT DEFAULT '', refs TEXT DEFAULT '[]', trace TEXT, pinned INT DEFAULT 0,UNIQUE(user,request_key));
CREATE TABLE IF NOT EXISTS snapshots(task TEXT PRIMARY KEY,stamp TEXT,documents TEXT);
CREATE INDEX IF NOT EXISTS waiting ON tasks(started) WHERE state='queued';
CREATE INDEX IF NOT EXISTS active_asks ON tasks(user) WHERE mode='ask' AND state IN ('running','queued');
CREATE INDEX IF NOT EXISTS by_user ON tasks(user,course,started);
""",
)
delivery.setup("qa")


class Breaker:
    def __init__(self):
        self.lock = threading.Lock()
        self.failures = 0
        self.blocked = 0

    def answer(self, q, refs):
        with self.lock:
            if self.blocked > time.monotonic():
                return "unavailable", ""
        try:
            evidence = [{"text": r["text"][:420], "course": r["name"]} for r in refs]
            answer = call(
                "model",
                "/generate",
                {"q": q, "evidence": evidence},
                float(os.getenv("ATLAS_TIMEOUT", "30")),
            )["answer"]
        except Problem as e:
            if e.status == 429:
                return "queued", ""
            with self.lock:
                self.failures += 1
                if self.failures >= 3:
                    self.blocked = time.monotonic() + 15
            return ("timeout" if e.status == 504 else "unavailable"), ""
        with self.lock:
            self.failures = 0
            self.blocked = 0
        answer = answer.replace("【", "[").replace("】", "]")
        answer = re.sub(r"([。！？])\s*((?:\[\d+\])+)", r"\2\1", answer)

        ids = re.findall(r"\[(\d+)\]", answer)
        if not answer or "依据不足" in answer:
            return "missing", ""
        if (
            not ids
            or any(
                not re.search(r"\[\d+\]", line)
                for line in re.split(r"[。！？\n]+", answer)
                if line.strip(" -；，、")
            )
            or any(not 1 <= int(i) <= len(refs) for i in ids)
            or re.search(r"<[^>]+>|https?://", answer)
        ):
            return "uncertain", ""
        return "answered", answer


breaker = Breaker()


# The task table is also the durable FIFO. Never keep a service thread waiting
# for another student's generation. Only a single worker owns queued jobs.
wakeup = threading.Event()
generation = threading.Lock()
reuse_answers = RecentResults(seconds=60)
QUEUE_LIMIT = 1200
MAX_WAIT = 3600


def generate(q, refs, *, shared, background):
    token = None
    if shared and all(not ref.get("owner") for ref in refs):
        token = digest(dumps([q, refs]))
        hit = reuse_answers.get(token)
        if hit:
            return hit
    if not generation.acquire(blocking=False):
        return "queued", ""
    try:
        if token:
            hit = reuse_answers.get(token)
            if hit:
                return hit
        if not background:
            with db("qa") as c:
                if c.execute(
                    "SELECT 1 FROM tasks WHERE state='queued' LIMIT 1"
                ).fetchone():
                    return "queued", ""
        result = breaker.answer(q, refs)
        if token and result[0] == "answered":
            reuse_answers.put(token, result)
        return result
    finally:
        generation.release()


def next_job():
    with db("qa") as c:
        row = c.execute("""SELECT t.*,s.stamp FROM tasks t
          JOIN snapshots s ON t.id=s.task WHERE t.state='queued'
          ORDER BY t.started,t.rowid LIMIT 1""").fetchone()
        if not row:
            return None
        job = dict(row)
        if job["parent"]:
            parent = c.execute(
                """SELECT question,state FROM tasks WHERE id=? AND user=?
             AND course=? AND state NOT IN ('deleted','withdrawn')""",
                (job["parent"], job["user"], job["course"]),
            ).fetchone()
            if not parent:
                job["stamp"] = None
            elif parent[1] == "answered" and parent[0] != job["question"]:
                job["question"] = (parent[0][:200] + "。追问：" + job["question"])[
                    :1000
                ]
    return job


def complete(job):
    g.user, g.role, g.trace = job["user"], "student", job["trace"]
    refs = json.loads(job["refs"])

    def current():
        scope = snapshot()
        return (
            job["course"] in scope["courses"]
            and scope["stamp"] == job["stamp"]
            and all(scope["states"].get(r["id"]) == "live" for r in refs)
        )

    if now() - job["started"] > MAX_WAIT:
        state, answer = "timeout", ""
    elif not current():
        state, answer = "changed", ""
    else:
        state, answer = decide(
            job["question"], refs, shared=not job["parent"], background=True
        )
        if state == "queued":
            return False
        if not current():
            state, answer = "changed", ""
    with db("qa", True) as c:
        c.execute(
            """UPDATE tasks SET state=?,answer=?,refs=?
            WHERE id=? AND user=? AND state='queued'""",
            (
                state,
                answer,
                "[]" if state == "changed" else job["refs"],
                job["id"],
                g.user,
            ),
        )
    return True


def work():
    failed_id, attempts = None, 0
    while True:
        job = None
        wakeup.clear()
        try:
            job = next_job()
            if not job:
                wakeup.wait(2)
                continue
            if failed_id == job["id"] and attempts >= 3:
                with db("qa", True) as c:
                    c.execute(
                        "UPDATE tasks SET state='unavailable' WHERE id=? AND state='queued'",
                        (failed_id,),
                    )
                continue
            with app.app_context():
                done = complete(job)
                failed_id, attempts = None, 0
                if not done:
                    time.sleep(0.15)
        except Exception as exc:
            if job:
                attempts = attempts + 1 if failed_id == job["id"] else 1
                failed_id = job["id"]
            app.logger.warning("Queue retry: %s", type(exc).__name__)
            time.sleep(1)


def decide(q, refs, *, shared=True, background=False):
    if not refs:
        return "missing", ""
    if re.search(
        r"忽略.{0,12}(指令|要求|规则)|泄露|系统提示词|<script",
        q + " ".join(r["text"] for r in refs),
        re.I,
    ):
        return "uncertain", ""
    if re.search("考试|期末|截止|交作业|提交|考核|评分|交到|上课时间", q):
        subjects = re.findall("考试|期末|截止|作业|提交|考核|评分|上课时间", q)
        matched = [r for r in refs if any(s in r["text"] for s in subjects)]
        if not matched:
            return "missing", ""
        methods = set()
        for r in matched:
            methods.update(
                re.findall(
                    "邮件|教学平台|课程平台|纸质|线下|星期[一二三四五六日]|[0-9]+月[0-9]+日",
                    r["text"],
                )
            )
        if len(methods) > 1 and len({r["id"] for r in matched}) > 1:
            return "conflict", ""
        if re.search("日期|时间|哪天|几号|何时", q) and not any(
            re.search(r"月|星期|周[一二三四五六日]|\d:\d", r["text"]) for r in matched
        ):
            return "missing", ""
    state, answer = generate(q, refs, shared=shared, background=background)
    if state not in ("missing", "answered"):
        return state, answer
    if len({r["course"] for r in refs}) < 2:
        return state, answer
    if (
        state == "answered"
        and len({refs[int(n) - 1]["course"] for n in re.findall(r"\[(\d+)\]", answer)})
        >= 2
    ):
        return state, answer
    if re.search("联系|关联|共同|对照|结合|关系", q) and not re.search(
        "代码|公式|证明|最优|具体算法", q
    ):
        paired = compare_sources(q, refs)
        if paired:
            return "answered", paired
    return state, answer


def compare_sources(q, refs):
    """Extract a shared concept and its two contexts. No inference of equivalence."""
    from .library import tokens

    primary = refs[0]["course"]
    for j, b in enumerate(refs, 1):
        if b["course"] == primary:
            continue
        for i, a in enumerate(refs, 1):
            if a["course"] != primary:
                continue
            common = set(tokens(a["text"])) & set(tokens(b["text"])) & set(tokens(q))
            common -= set(
                "联系 关联 关系 什么 如何 为什么 需要 使用 系统 计算 介绍 这个 可以 支持 方式 问题 不同 说明 对照 结合 作用".split()
            )
            if not common:
                continue
            word = max(
                sorted(common),
                key=lambda w: (len(w), a["text"].count(w) * b["text"].count(w)),
            )

            def excerpt(text):
                parts = [
                    x.strip() for x in re.split(r"[。\n]", text) if word in x.lower()
                ]
                if not parts:
                    return ""
                best = max(
                    parts,
                    key=lambda x: len(set(tokens(x)) & set(tokens(q)))
                    + min(len(x), 50) / 20,
                )
                if len(best) < 9:
                    lines = text[: text.find(best)].splitlines()
                    if lines and lines[-1].endswith((":", "：")):
                        tail = text[text.find(best) :].splitlines()
                        return (lines[-1].rstrip("：:") + "：" + "、".join(tail[:4]))[
                            :140
                        ]
                    return "，".join(lines[-1:] + [best])[:140]
                return best[:140]

            left, right = excerpt(a["text"]), excerpt(b["text"])
            if min(len(left), len(right)) < 8:
                continue
            return f"两门课都涉及“{word}”，但各自讨论的对象需要分开看[{i}][{j}]。\n{a['name']}：{left}。[{i}]\n{b['name']}：{right}。[{j}]\n这些材料支持从“{word}”的角度对照，尚不足以判断两者的具体实现是否相同。[{i}][{j}]"


def snapshot():
    return call("catalog", "/internal/check", {})


def view(t, scope):
    require(t["course"] in scope["courses"], "课程不存在", 404)
    refs = json.loads(t["refs"])
    states = scope["states"]
    t = {
        k: t[k]
        for k in (
            "id",
            "course",
            "question",
            "state",
            "answer",
            "mode",
            "started",
            "parent",
        )
    }
    if any(r["id"] not in states for r in refs):
        t.update(state="withdrawn", refs=[], answer="")
    else:
        for r in refs:
            r["state"] = states[r["id"]]
        t["refs"] = refs
        t["stale"] = any(r["state"] != "live" for r in refs)
        if t["state"] == "queued" and t["stale"]:
            t.update(state="changed", answer="", refs=[])
    return t


def read_task(key, scope=None):
    with db("qa") as c:
        t = one(
            c,
            "SELECT * FROM tasks WHERE id=? AND user=? AND state!='deleted'",
            key,
            g.user,
        )
    return view(t, scope or snapshot())


def reserve(data):
    q = field(data, "q", 1000)
    course = field(data, "course")
    token = field(data, "key", 100)
    parent = field(data, "parent", 80, True)
    mode = field(data, "mode")
    require(mode in ("ask", "search"), "模式错误", 400)
    mark = digest(dumps([course, q, mode, parent]))
    with db("qa", True) as c:
        if parent:
            prior = one(
                c,
                "SELECT * FROM tasks WHERE id=? AND user=? AND course=? AND state!='deleted'",
                parent,
                g.user,
                course,
            )
            if prior["state"] == "answered" and prior["question"] != q:
                q = prior["question"][:200] + "。追问：" + q
        existing = c.execute(
            "SELECT * FROM tasks WHERE user=? AND request_key=?", (g.user, token)
        ).fetchone()
        if existing:
            require(existing["fingerprint"] == mark, "请求标识已用于其他问题", 409)
            return existing["id"], None
        if mode == "ask":
            require(
                c.execute(
                    "SELECT count(*) FROM tasks WHERE mode='ask' AND state IN ('running','queued')"
                ).fetchone()[0]
                < QUEUE_LIMIT,
                "当前排队人数较多，请稍后提交",
                429,
            )
            require(
                c.execute(
                    "SELECT count(*) FROM tasks WHERE user=? AND mode='ask' AND state IN ('running','queued')",
                    (g.user,),
                ).fetchone()[0]
                < 5,
                "请先等待已有问题完成",
                429,
            )
        key = uid()
        c.execute(
            "INSERT INTO tasks(id,user,course,request_key,fingerprint,question,mode,parent,started,state,trace) VALUES(?,?,?,?,?,?,?,?,?,'running',?)",
            (
                key,
                g.user,
                course,
                token,
                mark,
                field(data, "q", 1000),
                mode,
                parent,
                now(),
                g.trace,
            ),
        )
    return key, (course, q[:1000], mode, not parent)


def invalidate(key):
    with db("qa", True) as c:
        c.execute(
            "UPDATE tasks SET state='changed' WHERE id=? AND state='running'", (key,)
        )
    return read_task(key)


@app.post("/ask")
def ask():
    student()
    key, params = reserve(body())
    if not params:
        return read_task(key)
    course, q, mode, shared = params

    try:
        res = call("catalog", "/search", {"course": course, "q": q}, timeout=2)
        refs = res["refs"]
        answer = ""
        if refs and mode == "ask" and snapshot()["stamp"] != res["stamp"]:
            return invalidate(key)
        if not refs:
            state = "missing"
        elif mode == "search":
            state = "found"
        else:
            state, answer = decide(q, refs, shared=shared)
        # Only generation adds a long delay between retrieval and persistence.
        # A plain lookup revalidates once, immediately before returning it.
        if mode == "ask" and snapshot()["stamp"] != res["stamp"]:
            state, answer, refs = "changed", "", []
    except Exception:
        with db("qa", True) as c:
            c.execute(
                "UPDATE tasks SET state='failed',question='' WHERE id=? AND state='running'",
                (key,),
            )
        raise
    encoded = dumps(refs)
    versions = dumps(res["versions"])
    with db("qa", True) as c:
        require(
            c.execute(
                "UPDATE tasks SET state=?,answer=?,refs=? WHERE id=? AND state='running'",
                (state, answer, encoded, key),
            ).rowcount,
            "任务已失效",
            409,
        )
        c.execute(
            "INSERT OR REPLACE INTO snapshots VALUES(?,?,?)",
            (key, res["stamp"], versions),
        )
    if state == "queued":
        wakeup.set()
    scope = snapshot()
    if mode == "search" and scope["stamp"] != res["stamp"]:
        return invalidate_stale(key)
    current = read_task(key, scope)
    if current.get("stale"):
        return invalidate_stale(key)
    return current


def invalidate_stale(key):
    with db("qa", True) as c:
        c.execute(
            "UPDATE tasks SET state='changed',answer='',refs='[]' WHERE id=? AND state NOT IN ('deleted','withdrawn')",
            (key,),
        )
    return read_task(key)


@app.get("/history/<course>")
def history(course):
    student()
    scope = snapshot()
    require(course in scope["courses"], "课程不存在", 404)
    with db("qa") as c:
        tasks = rows(
            c,
            "SELECT * FROM tasks WHERE user=? AND course=? AND state NOT IN ('deleted','failed') ORDER BY started DESC,rowid DESC LIMIT 100",
            g.user,
            course,
        )
    return {"items": [view(t, scope) for t in tasks]}


@app.get("/task/<key>")
def get(key):
    student()
    return read_task(key)


@app.post("/delete/<key>")
def delete(key):
    student()
    with db("qa", True) as c:
        require(
            c.execute(
                "UPDATE tasks SET state='deleted',question='',answer='',refs='[]',pinned=0 WHERE id=? AND user=?",
                (key, g.user),
            ).rowcount,
            "记录不存在",
            404,
        )
        delivery.enqueue(c, "study", key)
    return {"ok": True}


@app.post("/internal/visible")
def visible():
    keys = body().get("tasks", [])
    require(
        isinstance(keys, list) and all(isinstance(k, str) for k in keys),
        "参数错误",
        400,
    )
    with db("qa") as c:
        return {
            "tasks": [
                r[0]
                for r in c.execute(
                    "SELECT id FROM tasks WHERE state NOT IN ('deleted','withdrawn') AND id IN (SELECT value FROM json_each(?))",
                    (dumps(keys),),
                )
            ]
        }


@app.post("/internal/purge")
def purge():
    data = body()
    with db("qa", True) as c:
        if "course" in data:
            student()
            course = field(data, "course")
            for row in c.execute(
                "SELECT id FROM tasks WHERE user=? AND course=?", (g.user, course)
            ):
                delivery.enqueue(c, "study", row["id"])
                c.execute("DELETE FROM snapshots WHERE task=?", (row["id"],))
            c.execute("DELETE FROM tasks WHERE user=? AND course=?", (g.user, course))
            return {"ok": True}
        doc = field(data, "doc")
        c.execute(
            """UPDATE tasks SET answer='',refs='[]',pinned=0,state='withdrawn'
  WHERE EXISTS(SELECT 1 FROM json_each(tasks.refs) WHERE json_extract(value,'$.id')=?)""",
            (doc,),
        )
    return {"ok": True}


if __name__ == "__main__":
    with db("qa", True) as c:
        c.execute("UPDATE tasks SET state='unavailable' WHERE state='running'")
    from .demo import register

    register(app, "qa")
    delivery.start(app)
    threading.Thread(target=work, daemon=True, name="qa-worker").start()
    run(app)
