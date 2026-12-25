"""Unit and database integration checks. All course material is synthetic."""

import itertools

import numpy as np
import pytest

from services import common, concepts, demo, learning, library, semantic


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "DATA", tmp_path)
    monkeypatch.setattr(semantic, "encoder", None)
    library.setup()
    semantic.setup()
    with common.db("catalog", True) as c:
        library.initialize(c)
        yield c


@pytest.mark.parametrize("course", "cc cv fa os nt al ml as ds db cp".split())
def test_course_evidence(catalog, course):
    c = catalog
    demo.seed_materials(c)
    docs = library.valid(c, "student")
    source = next(d for d in docs if d["course"] == course)
    graph = concepts.graph(c, docs, course, source["term"])
    names = {n["name"] for n in graph["nodes"]}
    assert len(names) == len(graph["nodes"]) == 10
    links = graph["relations"]
    assert len({(e["a"], e["relation"], e["b"]) for e in links}) == len(links) == 9
    assert len({e["ref"]["page"] for e in links}) == 3
    reached = {links[0]["a"]}
    for edge in links:
        assert {edge["a"], edge["b"]} <= names and edge["a"] != edge["b"]
        ref = edge["ref"]
        assert ref["doc"] == source["id"] and ref["example"]
        answer = c.execute(
            "SELECT s.explanation FROM pages p JOIN solutions s ON p.id=s.page WHERE p.doc=? AND p.id=? AND p.loc=?",
            (ref["doc"], ref["page"], ref["loc"]),
        ).fetchone()
        assert answer and answer[0] == edge["detail"]
    for _ in range(len(names)):
        reached.update(e["b"] for e in links if e["a"] in reached)
    assert reached == names


def test_graph_distinguishes_same_page_from_teaching_relations(catalog):
    c = catalog

    def page(code, text, owner=""):
        doc = library.insert(c, code, code + owner, "课件", owner=owner, state="live")
        library.index_page(c, doc, "1", text)
        return doc

    main = page("os", "队列和栈，队列，栈")
    prior = page("ds", "队列")
    page("cc", "队列")
    page("os", "队列和数组", "student")

    def read():
        return concepts.graph(c, library.valid(c, "student"), "os", 4)

    graph = read()
    assert not graph["relations"] and len(graph["edges"]) == 1
    assert graph["edges"][0]["count"] == 1
    nodes = {n["name"]: n for n in graph["nodes"]}
    assert set(nodes) == {"队列", "栈"} and nodes["队列"]["count"] == 1
    assert [x["doc"] for x in nodes["队列"]["related"]] == [prior]
    c.execute("UPDATE docs SET state='stopped' WHERE id=?", (main,))
    assert not read()["nodes"] and not read()["edges"]


def test_policy_uses_only_current_shared_course_slides(catalog):
    c = catalog
    text = "作业提交截止日期是周五。"

    def add(code, kind, owner=""):
        doc = library.insert(c, code, kind + owner, kind, state="live", owner=owner)
        library.index_page(c, doc, "1", text)
        return doc

    add("ds", "课件")
    add("cc", "笔记", "student")
    add("cc", "电子教材")
    add("cc", "课件", "student")

    def refs():
        return library.search(c, "student", "cc", "作业提交截止日期")["refs"]

    assert not refs()
    allowed = add("cc", "课件")
    assert [r["id"] for r in refs()] == [allowed]
    library.remove(c, allowed)
    assert not refs()


class FixedEncoder:
    def encode(self, texts):
        return np.array([[1, 0]], dtype="<f4")


def add_vector(c, page, score, offset=0):
    vector = np.array([score, (1 - score**2) ** 0.5], dtype="<f4")
    c.execute("INSERT INTO bge_v1 VALUES(?,?,?)", (page, offset, vector.tobytes()))


@pytest.mark.parametrize(
    "score,expected", [(0.559, False), (0.56, True), (0.561, True)]
)
def test_vector_boundary(catalog, monkeypatch, score, expected):
    c = catalog
    monkeypatch.setattr(semantic, "encoder", FixedEncoder())
    doc = library.insert(c, "ds", "示例", "课件", state="live")
    pid = library.index_page(c, doc, "1", "队列按先进先出组织")
    add_vector(c, pid, score)
    refs = semantic.fuse(c, {doc: {}}, "排队", [], 3)
    assert [r["page"] for r in refs] == ([pid] if expected else [])


def test_rerank_dedup_limit_and_failure(catalog, monkeypatch):
    c = catalog
    doc = library.insert(c, "ds", "示例", "课件", state="live")
    ids = [library.index_page(c, doc, str(i), f"原文{i}") for i in range(13)]
    lexical = [dict(page=ids[0], text="首位原文"), dict(page=ids[1], text="原文1")]

    def query(limit=20):
        return semantic.fuse(c, {doc: {}}, "排队", lexical, limit)

    assert query() == lexical
    monkeypatch.setattr(semantic, "encoder", FixedEncoder())
    assert query() == lexical
    for i, pid in enumerate(ids[1:]):
        add_vector(c, pid, 0.95 - i * 0.02)
    add_vector(c, ids[1], 0.96, 176)
    refs = query()
    assert [r["page"] for r in refs] == ids[:11]
    assert refs[1]["match"] == "关键词与语义" and refs[2]["match"] == "语义"
    assert query(3) == refs[:3]

    def unavailable(_):
        raise RuntimeError("encoder offline")

    monkeypatch.setattr(semantic.encoder, "encode", unavailable)
    assert query() == lexical


@pytest.mark.parametrize(
    "valid,objective,shared", list(itertools.product([False, True], repeat=3))
)
def test_class_decision_table(valid, objective, shared):
    bank = {("d", 1): dict(title="原理", loc="1", body="队列")} if valid else {}
    events = [
        dict(
            doc="d",
            page=1,
            user=str(i),
            objective=objective,
            shared=shared,
            outcome="需巩固",
        )
        for i in range(5)
    ]
    assert bool(learning.summarize(events, bank)) == (valid and objective and shared)


@pytest.mark.parametrize("count", [4, 5, 6])
def test_small_path_independent_of_item(count):
    bank = {("d", 1): dict(title="原理", loc="1", body="队列")}
    events = [
        dict(
            doc="d", page=1, user=str(i), objective=True, shared=True, outcome="需巩固"
        )
        for i in range(15)
    ]
    retries = [dict(e, outcome="正确") for e in events[:count]]
    still = events[6:11]
    row = learning.summarize(events + retries + still + retries, bank)[0]
    assert row["missed"] == 15
    assert row["paths"].get("首次答错 → 重练正确") == (count if count >= 5 else None)
    assert row["paths"]["首次答错 → 仍需巩固"] == 5
    assert row["paths"].get("首次答错 → 尚未重练") == (
        10 - count if count <= 5 else None
    )


def test_asking_and_self_grading_are_not_objective_errors():
    questions = [
        dict(question="队列是什么", ask_count=3, refs=[dict(title="数据结构")])
    ]
    topic = learning.learning_topics(questions, [])[0]
    assert topic["asked"] == 3 and topic["open"] == topic["retried"] == 0
    item = dict(topic="队列", objective=False, state="已订正", next_outcome="正确")
    topic = learning.learning_topics(questions, [item])[0]
    assert topic["fixed"] == 1 and topic["retried"] == topic["next_correct"] == 0


@pytest.fixture
def learning_session(tmp_path, monkeypatch):
    from flask import Flask, g
    from services import study

    with common.db("study") as c:
        ddl = ";".join(
            row[0]
            for row in c.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL"
            )
        )
    monkeypatch.setattr(common, "DATA", tmp_path)
    common.schema("study", ddl)
    app = Flask(__name__)
    state = {"doc": "live"}

    def call(service, path, *args, **kwargs):
        if service == "qa" and path == "/history/ds":
            return {"items": []}
        if path == "/internal/practice/ds":
            return {
                "items": [
                    dict(
                        id="doc",
                        page=1,
                        loc="1",
                        title="结构",
                        body="队列特点\nA. 先进先出\nB. 后进先出",
                        answer="A",
                        explanation="先进先出",
                    )
                ]
            }
        if path == "/internal/check":
            return {"courses": ["ds"], "states": state}
        if service == "model" and path == "/generate":
            raise common.Problem(503, "offline")
        raise AssertionError(path)

    monkeypatch.setattr(learning, "call", call)

    def act(user, action, payload=None):
        with app.test_request_context("/", method="POST", json=payload):
            g.user = user
            g.role = "admin" if user == "teacher" else "student"
            if action == "attempt":
                return learning.attempt("ds", "doc", 1)
            return getattr(learning, action)("ds")

    assert study.app
    return act, state


def test_opt_out_erases_sharing_not_personal_work(learning_session):
    act, _ = learning_session

    def items():
        return act("teacher", "class_view")["items"]

    def submit(user, key):
        return act(user, "attempt", dict(key=key, choice="B"))

    for u in "abcde":
        submit(u, "before")
        act(u, "consent", dict(enabled=True))
    assert not items()
    for u in "abcd":
        submit(u, "after")
        submit(u, "after")
    assert not items()
    submit("e", "after")
    assert items()[0]["missed"] == 5
    act("e", "consent", dict(enabled=False))
    assert not items()
    assert act("e", "insights")["mistakes"][0]["tries"] == 2
    act("e", "consent", dict(enabled=True))
    assert not items()
    submit("e", "fresh")
    assert items()[0]["missed"] == 5


def test_attempt_change_and_coach_fallback(learning_session):
    act, state = learning_session

    def answer(key, choice):
        return act("a", "attempt", dict(key=key, choice=choice))

    with pytest.raises(common.Problem) as invalid:
        answer("bad", "Z")
    assert invalid.value.status == 400
    state["doc"] = "withdrawn"
    with pytest.raises(common.Problem) as stale:
        answer("stale", "B")
    assert stale.value.status == 409
    state["doc"] = "live"
    assert not act("a", "insights")["mistakes"]
    answer("first", "B")
    with pytest.raises(common.Problem) as duplicate:
        answer("first", "A")
    assert duplicate.value.status == 409
    advice = act("a", "coach", {})
    assert not advice["ai"] and advice["tip"] and advice["source"] == "结构 · 1"
    answer("retry", "A")
    assert act("a", "insights")["mistakes"][0]["state"] == "已订正"
    with pytest.raises(common.Problem) as done:
        act("a", "coach", {})
    assert done.value.status == 409


def test_source_cap_and_unrelated_slide(catalog):
    c = catalog
    doc = library.insert(c, "se", "软件测试", "课件", state="live")
    library.index(
        c,
        doc,
        [("第 59 页", "无关的课程说明")]
        + [(str(i), "白盒测试与黑盒测试") for i in range(4)],
    )
    graph = concepts.graph(c, library.valid(c, "student"), "se", 5)
    assert not graph["syllabus"]["coverageRef"]
    assert len(graph["nodes"]) == 2
    assert all(n["count"] == 4 and len(n["sources"]) == 3 for n in graph["nodes"])
    assert graph["edges"][0]["count"] == 4


def test_long_page_offset_and_repeated_excerpt(catalog, monkeypatch):
    c = catalog
    doc = library.insert(c, "ds", "示例", "课件", state="live")
    text = "甲" * 420 + "队列是先进先出结构"
    ids = [library.index_page(c, doc, str(i), text) for i in range(2)]
    for i, pid in enumerate(ids):
        add_vector(c, pid, 0.9 - i * 0.1, 420)
    monkeypatch.setattr(semantic, "encoder", FixedEncoder())
    refs = semantic.fuse(c, {doc: {}}, "排队", [dict(page=ids[0], text=text[:420])], 3)
    assert len(refs) == 1
    assert refs[0]["page"] == ids[0] and "先进先出" in refs[0]["text"]


def test_question_direction_condition_and_retry():
    from services.review import group_questions

    def ask(i, text, parent=None):
        return dict(id=i, question=text, parent=parent)

    items = [
        ask(5, "语句覆盖能否保证分支覆盖？"),
        ask(4, "分支覆盖能否保证语句覆盖？"),
        ask(3, "请问队列是什么？"),
        ask(2, "什么是队列", 1),
        ask(1, "什么是队列"),
    ]
    rows = group_questions(items, {})
    assert [r["id"] for r in rows] == [5, 4, 3]
    assert [r["ask_count"] for r in rows] == [1, 1, 2]


def test_quiz_mixes_skips_self_assessment_and_retries(learning_session, monkeypatch):
    act, state = learning_session
    ref = dict(
        id="doc",
        page=1,
        title="结构",
        loc="1",
        text="队列在一端添加元素，在另一端移除元素。",
    )
    task = dict(
        id="q",
        parent=None,
        state="answered",
        refs=[ref],
        answer="队列。[1]",
        question="什么是队列",
        started=1,
    )
    original = learning.call

    def history(service, path, *args, **kwargs):
        if service == "qa":
            return {"items": [task, dict(task, id="q2", started=2)]}
        return original(service, path, *args, **kwargs)

    monkeypatch.setattr(learning, "call", history)
    with common.db("study", True) as c:
        for i, grades in enumerate(
            [
                ["复习", "跳过", "复习", "跳过", "跳过"],
                ["掌握", "跳过", "掌握", "跳过", "跳过"],
            ]
        ):
            c.execute(
                "INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",
                (str(i), "q", "a", "[]", "[]", common.dumps(grades), i + 3, str(i)),
            )
    stats = act("a", "insights")
    assert stats["asks"] == 2 and stats["questions"] == 1
    assert stats["practiced"] == 2 and stats["objective"] == 1
    assert len(stats["mistakes"]) == 2 and all(
        m["state"] == "已订正" for m in stats["mistakes"]
    )
    assert stats["topics"][0]["next_correct"] == stats["topics"][0]["retried"] == 1
    state["doc"] = "stopped"
    expired = act("a", "insights")
    assert not expired["mistakes"] and not expired["timeline"] and not expired["asks"]
