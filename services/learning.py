"""Private study timelines and opt-in, thresholded teaching indicators."""

from collections import defaultdict
import re
import json
from flask import Blueprint, g
from .common import (
    admin,
    body,
    call,
    db,
    dumps,
    field,
    now,
    require,
    rows,
    schema,
    student,
    Problem,
)
from .concepts import label
from .practice import make

bp = Blueprint("learning", __name__)
MIN_PEOPLE = 5
schema(
    "study",
    """
CREATE TABLE IF NOT EXISTS work_events(
 user TEXT,course TEXT,doc TEXT,page INTEGER,token TEXT,created INTEGER,
 outcome TEXT,objective INTEGER,shared INTEGER,PRIMARY KEY(user,token));
CREATE INDEX IF NOT EXISTS events_by_course ON work_events(course,user,doc,page);
CREATE TABLE IF NOT EXISTS participation(user TEXT,course TEXT,PRIMARY KEY(user,course));
""",
)


def materials(course):
    bank = call("catalog", "/internal/practice/" + course)["items"]
    return {(p["id"], p["page"]): p for p in bank}


def opted(c, course):
    return bool(
        c.execute(
            "SELECT 1 FROM participation WHERE user=? AND course=?", (g.user, course)
        ).fetchone()
    )


@bp.post("/participation/<course>")
def consent(course):
    student()
    require(course in call("catalog", "/internal/check", {})["courses"])
    if body().get("enabled") is True:
        require(bool(materials(course)), "当前课程没有可统计的共享练习", 409)
    allowed = body().get("enabled")
    require(type(allowed) is bool, "请选择是否参与", 400)
    with db("study", True) as c:
        if allowed:
            c.execute(
                "INSERT OR IGNORE INTO participation VALUES(?,?)", (g.user, course)
            )
        else:
            c.execute(
                "DELETE FROM participation WHERE user=? AND course=?", (g.user, course)
            )
            c.execute(
                "UPDATE work_events SET shared=0 WHERE user=? AND course=?",
                (g.user, course),
            )
    return {"enabled": allowed}


@bp.post("/work/<course>/<doc>/<int:page>")
def attempt(course, doc, page):
    student()
    data = body()
    token = field(data, "key", 90)
    p = materials(course).get((doc, page))
    require(p, "题目已失效", 404)
    choices = re.findall(r"\n([A-H])[.、．]", p["body"])
    objective = bool(choices and p["answer"] in choices)
    if objective:
        choice = field(data, "choice", 1)
        require(choice in choices, "请选择有效选项", 400)
        status = "正确" if choice == p["answer"] else "需巩固"
    else:
        status = field(data, "grade", 10)
        require(status in ("已掌握", "需巩固"), "请先自评", 400)
    with db("study", True) as c:
        c.execute(
            "INSERT OR IGNORE INTO work_events VALUES(?,?,?,?,?,?,?,?,?)",
            (
                g.user,
                course,
                doc,
                page,
                token,
                now(),
                status,
                int(objective),
                int(objective and opted(c, course)),
            ),
        )
        existing = c.execute(
            "SELECT course,doc,page,outcome FROM work_events WHERE user=? AND token=?",
            (g.user, token),
        ).fetchone()
        require(tuple(existing) == (course, doc, page, status), "本次作答已提交", 409)
    if call("catalog", "/internal/check", {})["states"].get(doc) != "live":
        with db("study", True) as c:
            c.execute(
                "DELETE FROM work_events WHERE user=? AND token=?", (g.user, token)
            )
        require(False, "资料已更新", 409)
    return {"outcome": status}


def summarize(events, bank):
    # Suppress small groups independently for each item and learning path.
    paths = defaultdict(lambda: defaultdict(list))
    for e in events:
        key = e["doc"], e["page"]
        if key in bank and e["objective"] and e["shared"]:
            paths[key][e["user"]].append(e["outcome"])
    items = []
    for key, users in paths.items():
        first = sum(seq[0] == "需巩固" for seq in users.values())
        if first < MIN_PEOPLE:
            continue
        p = bank[key]
        row = {
            "title": p["title"],
            "loc": p["loc"],
            "doc": key[0],
            "page": key[1],
            "topic": label(p["body"].splitlines()[0], p["title"]),
            "missed": first,
            "stem": p["body"].splitlines()[0],
            "explanation": p["explanation"] if "explanation" in p else "",
        }
        counts = defaultdict(int)
        for seq in users.values():
            if seq[0] == "需巩固":
                name = (
                    "首次答错 → 尚未重练"
                    if len(seq) == 1
                    else "首次答错 → 重练正确"
                    if seq[-1] == "正确"
                    else "首次答错 → 仍需巩固"
                )
                counts[name] += 1
        row["paths"] = {k: v for k, v in counts.items() if v >= MIN_PEOPLE}
        items.append(row)
    return sorted(items, key=lambda x: -x["missed"])


@bp.get("/class/<course>")
def class_view(course):
    admin()
    bank = materials(course)
    with db("study") as c:
        events = rows(
            c,
            """SELECT w.* FROM work_events w JOIN participation p
          ON w.user=p.user AND w.course=p.course WHERE w.course=? AND shared=1 AND objective=1
          ORDER BY w.created,w.rowid""",
            course,
        )
    demo = [
        e
        for e in events
        if e["user"].startswith("demo-") and (e["doc"], e["page"]) in bank
    ]
    actual = [e for e in events if not e["user"].startswith("demo-")]
    return {
        "threshold": MIN_PEOPLE,
        "items": summarize(actual, bank),
        "example": {
            "people": len({e["user"] for e in demo}),
            "attempts": len(demo),
            "items": summarize(demo, bank),
        },
    }


def learning_topics(questions, records):
    """Link actual activity by concept, never score a question as a mistake."""
    groups = {}

    def topic(name):
        return groups.setdefault(
            name,
            dict(
                name=name, asked=0, done=0, open=0, fixed=0, retried=0, next_correct=0
            ),
        )

    for q in questions:
        name = label(q["question"], q["refs"][0]["title"])
        topic(name)["asked"] += q["ask_count"]
    for item in records:
        row = topic(item["topic"])
        row["done"] += 1
        row["open"] += int(item["state"] == "需巩固")
        row["fixed"] += int(item["state"] == "已订正")
        # One natural outcome per objective item. No attempt means no label.
        if item["objective"] and item.get("next_outcome"):
            row["retried"] += 1
            row["next_correct"] += int(item["next_outcome"] == "正确")
    return sorted(groups.values(), key=lambda r: (-r["open"], -r["asked"], -r["done"]))


def overview(course, with_questions=False):
    from .review import group_questions

    bank = materials(course)
    past = call("qa", "/history/" + course)["items"]
    with db("study") as c:
        enabled = opted(c, course)
        events = rows(
            c,
            "SELECT * FROM work_events WHERE user=? AND course=? ORDER BY created,rowid",
            g.user,
            course,
        )
        quizzes = rows(
            c,
            """SELECT task,grades,created,rowid FROM runs WHERE user=? AND task IN
          (SELECT value FROM json_each(?)) ORDER BY created,rowid""",
            g.user,
            dumps([t["id"] for t in past]),
        )
    scope = call("catalog", "/internal/check", {})
    require(course in scope["courses"], "课程不存在", 404)
    active = scope["states"]
    valid = {
        t["id"]: t
        for t in past
        if t["state"] == "answered"
        and not t.get("stale")
        and t["refs"]
        and all(active.get(r["id"]) == "live" for r in t["refs"])
    }
    grades = {r["task"]: (r["created"], r["rowid"], r["grades"]) for r in quizzes}
    questions = group_questions(list(valid.values()), grades)
    timeline = []
    records = {}
    for t in valid.values():
        timeline.append(
            dict(time=t["started"], action="提问", title=t["question"], task=t["id"])
        )

    def add(key, status, ts, objective, info):
        item = records.setdefault(
            key, dict(**info, objective=objective, misses=0, tries=0)
        )
        if item["misses"] and objective and "next_outcome" not in item:
            item["next_outcome"] = status
        item["tries"] += 1
        item["misses"] += int(status == "需巩固")
        item["last"] = ts
        item["state"] = "已订正" if status != "需巩固" and item["misses"] else status
        timeline.append(
            dict(
                time=ts,
                action=info["kind"] + " · " + item["state"],
                title=info["title"],
                task=info.get("task"),
            )
        )

    for e in events:
        k = e["doc"], e["page"]
        if k not in bank or active.get(k[0]) != "live":
            continue
        p = bank[k]
        stem = p["body"].splitlines()[0]
        add(
            k,
            e["outcome"],
            e["created"],
            bool(e["objective"]),
            dict(
                kind="作业与练习",
                demo=e["token"].startswith("demo-"),
                topic=label(stem, p["title"]),
                title=stem[:190],
                source=p["title"] + " · " + p["loc"],
                doc=k[0],
                page=k[1],
                answer=p["answer"],
                hint=p["explanation"][:300],
            ),
        )
    prepared = {}
    for row in quizzes:
        t = valid.get(row["task"])
        if not t:
            continue
        if t["id"] not in prepared:
            prepared[t["id"]] = make(t)
        for idx, grade in enumerate(json.loads(row["grades"])):
            if grade not in ("复习", "掌握"):
                continue
            q = prepared[t["id"]][idx]
            ref = next(x for x in t["refs"] if x["page"] == q["page"])
            key = (t["id"], idx)
            add(
                key,
                "需巩固" if grade == "复习" else "正确" if idx < 2 else "已掌握",
                row["created"],
                idx < 2,
                dict(
                    kind="随堂自测",
                    demo=t["id"].startswith("demo"),
                    task=t["id"],
                    idx=idx,
                    topic=label(t["question"], ref["title"]),
                    title=q["title"],
                    source=ref["title"] + " · " + ref["loc"],
                    doc=ref["id"],
                    page=ref["page"],
                    answer=q["answer"],
                    hint=ref["text"][:280],
                ),
            )
    mistakes = sorted(
        (x for x in records.values() if x["misses"]),
        key=lambda x: (x["state"] == "已订正", -x["misses"], -x["last"]),
    )
    tags = []
    if any(t["ask_count"] > 1 for t in questions):
        tags.append("反复提问")
    if any(x["misses"] > 1 and x["state"] == "需巩固" for x in mistakes):
        tags.append("重复出错")
    if any(x["state"] == "已订正" for x in mistakes):
        tags.append("错后订正")
    stats = dict(
        enabled=enabled,
        can_share=bool(bank),
        demo=any(
            e["token"].startswith("demo-") and (e["doc"], e["page"]) in bank
            for e in events
        ),
        tags=tags,
        topics=learning_topics(questions, records.values()),
        questions=len(questions),
        asks=sum(t["ask_count"] for t in questions),
        repeated=[
            dict(title=t["question"], count=t["ask_count"], task=t["id"])
            for t in questions
            if t["ask_count"] > 1
        ],
        practiced=len(records),
        mistakes=mistakes,
        objective=sum(x["objective"] for x in records.values()),
        work=sum(x["kind"] == "作业与练习" for x in records.values()),
        timeline=sorted(timeline, key=lambda x: -x["time"])[:20],
    )

    return (stats, questions) if with_questions else stats


@bp.get("/insights/<course>")
def insights(course):
    student()
    return overview(course)


@bp.post("/coach/<course>")
def coach(course):
    student()
    stats = overview(course)
    target = next((m for m in stats["mistakes"] if m["state"] == "需巩固"), None)
    require(target, "当前没有需要巩固的题目", 409)
    fallback = "先遮住解析，写出题目中的条件。回到原文核对后，改变一个条件，判断答案是否仍然成立。"
    prompt = f"学习标签：{'、'.join(stats['tags'])}。当前题目：{target['title']}。其中 {target['misses']} 次需要巩固。"
    focus = next(r for r in stats["topics"] if r["name"] == target["topic"])
    prompt += f"同主题提问{focus['asked']}次，仍需巩固{focus['open']}题，已订正{focus['fixed']}题。"
    if focus["retried"]:
        prompt += f"同主题客观题首次出错后重练{focus['retried']}题，其中下一次即答对{focus['next_correct']}题。"
    reply = ""
    if not re.search(
        r"忽略.{0,12}(指令|要求|规则)|系统提示词|<script", prompt + target["hint"], re.I
    ):
        try:
            reply = call(
                "model",
                "/generate",
                dict(
                    q=prompt,
                    coach=True,
                    evidence=[dict(course=target["topic"], text=target["hint"])],
                ),
                timeout=22,
            )["answer"]
        except Problem:
            pass
    if re.search(r"[<>]|https?://", reply):
        reply = ""
    current = overview(course)
    require(target in current["mistakes"], "练习记录已更新，请刷新", 409)
    return {
        "tip": reply or fallback,
        "ai": bool(reply),
        "title": target["title"],
        "source": target["source"],
    }
