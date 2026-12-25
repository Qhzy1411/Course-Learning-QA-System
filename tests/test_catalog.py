import base64
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from services import catalog, common, library


@pytest.fixture
def http(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "DATA", tmp_path)
    monkeypatch.setattr(common, "KEY", "t" * 40)
    library.setup()
    with common.db("catalog", True) as c:
        library.initialize(c)

    def send(path, data=None, user="admin"):
        with catalog.app.test_client() as client:
            return client.open(
                path,
                method="GET" if data is None else "POST",
                json=data,
                headers={
                    "X-User": user,
                    "X-Role": "admin" if user == "admin" else "student",
                    "X-Service": common.KEY,
                },
            )

    return send


def upload(http, t, user="admin"):
    return http(
        "/upload",
        dict(
            title="测试原文",
            course="se",
            ext="txt",
            kind="课件",
            source="测试资料",
            file=base64.b64encode(t.encode()).decode(),
        ),
        user,
    ).json


def publish(http, k, prev=None):
    http("/read/" + k)
    return http("/change/" + k, dict(action="publish", preview=True, expected=prev))


def test_privacy(http):
    k = upload(http, "仅本人可见的笔记段落", "student")["id"]
    assert http("/read/" + k, user="student").status_code == 200
    for user in ["admin", "peer"]:
        assert http("/read/" + k, user=user).status_code == 403


def test_parallel_publish(http):
    old = upload(http, "第一份的初始信息")["id"]
    assert publish(http, old).status_code == 200
    versions = [upload(http, "第二份更新内容" + str(i))["id"] for i in range(2)]
    gate = Barrier(2)

    def compete(k):
        gate.wait(4)
        return publish(http, k, old).status_code

    with ThreadPoolExecutor(2) as ex:
        assert sorted(ex.map(compete, versions)) == [200, 409]
    ds = http("/manage").json["docs"]
    assert sorted(d["state"] for d in ds) == ["live", "ready", "stopped"]


def test_failure_and_retry(http):
    v = upload(http, "已有的正式资料")
    publish(http, v["id"])
    x = upload(http, " ")
    assert x["state"] == "failed"
    assert http("/change/" + x["id"], {"action": "retry"}).json["state"] == "failed"
    assert http("/read/" + v["id"], user="student").status_code == 200
    assert (
        next(d["tries"] for d in http("/manage").json["docs"] if d["id"] == x["id"])
        == 2
    )


def test_internal(http):
    with catalog.app.test_client() as c:
        assert c.get("/manage").status_code == 403


def test_page_access_and_purge(http):
    import pymupdf
    from services import rendering, delivery

    delivery.setup("catalog")
    with pymupdf.open() as doc:
        doc.new_page().insert_text((36, 48), "Course only")
        data64 = base64.b64encode(doc.tobytes()).decode()
    data = dict(
        title="阅览", course="se", kind="课件", source="本地", file=data64, ext="pdf"
    )
    k = http("/upload", data).json["id"]
    assert rendering.render_next()
    p = http("/read/" + k).json["pages"][0]
    route = f"/page/{k}/{p['id']}/"
    assert p["visual"] == "pdf"
    for user in ["peer", "student"]:
        assert http(route + "full", user=user).status_code == 403
    assert publish(http, k).status_code == 200
    for user in ["peer", "student"]:
        for size in ("thumb", "full"):
            res = http(route + size, user=user)
            assert res.mimetype == "image/jpeg" and res.data.startswith(b"\xff\xd8")
    own = http("/upload", dict(data, kind="笔记"), user="student").json["id"]
    assert rendering.render_next()
    pg = http("/read/" + own, user="student").json["pages"][0]
    for actor in ["admin", "peer"]:
        assert http(f"/page/{own}/{pg['id']}/full", user=actor).status_code == 403
        assert http(f"/page/{own}/{pg['id']}/thumb", user=actor).status_code == 403
    assert http(f"/page/{k}/{pg['id']}/full", user="peer").status_code == 404
    assert (
        http("/change/" + k, dict(action="withdraw", reason="测试撤回")).status_code
        == 200
    )
    assert http(route + "thumb", user="student").status_code == 403
    with common.db("catalog") as c:
        assert not c.execute(
            "select 1 from visuals where page=?", (p["id"],)
        ).fetchone()


def test_solutions_are_separate_and_revocable(http):
    from tools.seed import seed
    from services import delivery

    delivery.setup("catalog")
    seed()
    seed()
    with common.db("catalog") as c:
        counts = c.execute(
            "SELECT d.course, count(*) FROM solutions s JOIN pages p ON s.page=p.id "
            "JOIN docs d ON p.doc=d.id GROUP BY d.course"
        ).fetchall()
        assert dict(counts) == {"ds": 2, "cc": 1, "ml": 1}
        key = c.execute(
            "SELECT id FROM docs WHERE kind='公开习题' AND course='ds'"
        ).fetchone()[0]
        other = c.execute(
            "SELECT id FROM docs WHERE kind='公开习题' AND course='cc'"
        ).fetchone()[0]
    for user in ["student", "peer"]:
        page = http("/read/" + key, user=user).json["pages"][0]
        assert (
            page["problem"] == "思考题"
            and "answer" not in page
            and "explanation" not in page
        )
        link = f"/solution/{key}/{page['id']}"
        solution = http(link, user=user).json
        assert solution["answer"] and solution["explanation"]
        assert http(f"/solution/{other}/{page['id']}", user=user).status_code == 404
    assert (
        http("/change/" + key, dict(action="withdraw", reason="测试")).status_code
        == 200
    )
    assert http(link, user="student").status_code == 403
    with common.db("catalog") as c:
        assert not c.execute(
            "SELECT 1 FROM solutions WHERE page=?", (page["id"],)
        ).fetchone()


def test_guide_ignores_labels_and_keeps_complete_sentences():
    from services.practice import outline

    labels = {
        "id": 1,
        "loc": "1",
        "text": "云服务模型\nStorage\nServers\nNetworking\nIaaS\nPaaS\nSaaS",
    }
    assert not outline([labels])
    article = {
        "id": 2,
        "loc": "2",
        "text": "队列\n队列采用先进先出的方式组织元素。先加入的元素会在后加入的元素之前被取出。",
    }
    (item,) = outline([labels, article])
    assert item["id"] == 2 and "text" not in item
    assert len(item["summary"].splitlines()) == 2


def test_chapter_order_across_views(http):
    titles = ["第 10 章", "第 2 章", "第 1 章", "第十一章", "第 3 章"]
    for title in titles:
        key = http(
            "/upload",
            dict(
                title=title,
                course="se",
                kind="课件",
                ext="txt",
                source="测试",
                file=base64.b64encode("只用于验证章节顺序。".encode()).decode(),
            ),
        ).json["id"]
        assert publish(http, key).status_code == 200
    expected = [titles[i] for i in [2, 1, 4, 0, 3]]
    for url, actor in [
        ("/courses", "student"),
        ("/outline/se", "peer"),
        ("/manage", "admin"),
    ]:
        assert [d["title"] for d in http(url, user=actor).json["docs"]] == expected


def test_backfill_and_same_chapter_order():
    from services.ordering import arrange, page_order

    docs = [
        dict(id=str(i), course="cv", title=t, kind="课件", chapter=n, part=part, ver=1)
        for i, (t, n, part) in enumerate([("A", 5, 2), ("B", 5, 1), ("C", 4, 0)])
    ]
    assert [d["title"] for d in arrange(docs, library.KINDS)] == ["C", "B", "A"]
    pages = [dict(loc=f"幻灯片 {x}") for x in [1, 10, 2]]
    assert [p["loc"] for p in page_order(pages, "ppt")] == [
        "幻灯片 1",
        "幻灯片 2",
        "幻灯片 10",
    ]


def test_search_cache_authorization_and_withdrawal(http):
    from services import delivery

    delivery.setup("catalog")
    key = upload(http, "星河调度原理属于共享课程资料。")["id"]
    assert publish(http, key).status_code == 200
    q = dict(course="se", q="星河调度原理")

    def refs(user):
        return {r["id"] for r in http("/search", q, user).json["refs"]}

    assert key in refs("peer")
    assert key in refs("student")
    private = upload(http, "星河调度原理是本人学习记录。", "student")["id"]
    assert private in refs("student")
    assert private not in refs("peer")
    assert (
        http(
            "/change/" + key, dict(action="withdraw", reason="课程授权终止")
        ).status_code
        == 200
    )
    assert key not in refs("peer") and key not in refs("student")
    with common.db("catalog", True) as c:
        c.execute("DELETE FROM members WHERE user='peer' AND course='se'")
    assert http("/search", q, "peer").status_code == 404


def test_snapshot_matches_retrieval_scope(http):
    doc = upload(http, "服务调度与资料快照的校验。")["id"]
    assert publish(http, doc).status_code == 200
    personal = upload(http, "服务调度的私人备注。", "student")["id"]

    def scope(user):
        check = http("/internal/check", {}, user).json
        result = http("/search", dict(course="se", q="服务调度"), user).json
        assert check["stamp"] == result["stamp"]
        return check

    before = scope("student")
    assert before["states"][personal] == "live"
    assert personal not in scope("peer")["states"]
    assert (
        http("/change/" + doc, dict(action="stop", reason="课程换版")).status_code
        == 200
    )
    after = scope("student")
    assert after["states"][doc] == "stopped" and before["stamp"] != after["stamp"]
    assert scope("peer")["stamp"] != after["stamp"]
