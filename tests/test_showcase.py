"""Regression tests for synthetic learners and visible syllabus sources."""

from services import common, demo, library, syllabus


def test_syllabus_structure():
    m = syllabus.course_map(None, [])
    chapters = m["chapters"]
    assert [ch["number"] for ch in chapters] == list(range(1, 9))
    assert sum(len(g["points"]) for ch in chapters for g in ch["groups"]) >= 350
    groups = {
        g["name"]: [p["name"] for p in g["points"]] for g in chapters[5]["groups"]
    }
    assert groups["黑盒测试"] == [
        "等价类划分法",
        "边界值分析法",
        "判定表",
        "错误推断法",
    ]
    assert groups["白盒测试"] == [
        "语句覆盖",
        "分支覆盖",
        "条件覆盖",
        "分支-条件覆盖",
        "条件组合覆盖",
        "路径覆盖",
    ]
    assert groups["测试层次"] == ["单元测试", "集成测试", "系统测试", "验收测试"]
    assert set(m["coverage"]) == {
        ("条件组合覆盖", "分支-条件覆盖"),
        ("分支-条件覆盖", "分支覆盖"),
        ("分支-条件覆盖", "条件覆盖"),
        ("分支覆盖", "语句覆盖"),
        ("路径覆盖", "分支覆盖"),
    }
    assert not m["coverageRef"]


def test_current_slide_only(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "DATA", tmp_path)
    library.setup()
    with common.db("catalog", True) as c:
        library.initialize(c)

        def slide():
            return syllabus.course_map(c, library.valid(c, "student"))["coverageRef"]

        d = library.insert(c, "se", "软件测试", "课件", state="live")
        library.index_page(c, d, "第 59 页", "覆盖准则的包含关系")
        assert slide()["doc"] == d
        c.execute("UPDATE docs SET ver=2 WHERE id=?", (d,))
        assert not slide()
        c.execute("UPDATE docs SET ver=1 WHERE id=?", (d,))
        library.remove(c, d)
        assert not slide()
        private = library.insert(
            c, "se", "软件测试", "课件", owner="student", state="live"
        )
        library.index_page(c, private, "第 59 页", "覆盖准则的包含关系")
        assert not slide()


def test_demo_repeat_and_consent(tmp_path, monkeypatch):
    from services import learning, study, qa

    # Copy schema only from the isolated pytest collection store.
    schemas = {}
    for service in ("study", "qa"):
        with common.db(service) as c:
            schemas[service] = ";".join(
                r[0]
                for r in c.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL"
                )
            )
    monkeypatch.setattr(common, "DATA", tmp_path)
    library.setup()
    for service, sql in schemas.items():
        common.schema(service, sql)
    with common.db("catalog", True) as c:
        library.initialize(c)
        demo.seed_materials(c)
        refs = demo.examples(c)
        demo.seed_materials(c)
        assert len(refs) == 36 and refs == demo.examples(c)
        assert len({r["course"] for r in refs}) == 12
    with common.db("qa", True) as c:
        for _ in range(2):
            demo.seed_qa(c, refs)
            assert c.execute("SELECT count(*) FROM tasks").fetchone()[0] == 72
        assert qa.app
    with common.db("study", True) as c:
        demo.seed_study(c, refs)
        n = c.execute("SELECT count(*) FROM work_events").fetchone()[0]
        demo.seed_study(c, refs)
        assert c.execute("SELECT count(*) FROM work_events").fetchone()[0] == n
        assert not c.execute(
            "SELECT 1 FROM work_events WHERE shared=1 AND user IN ('student','peer')"
        ).fetchone()
        assert not c.execute(
            "SELECT 1 FROM participation WHERE user IN ('student','peer')"
        ).fetchone()
    monkeypatch.setattr(
        learning,
        "materials",
        lambda code: {
            (r["id"], r["page"]): dict(r, body=r["prompt"])
            for r in refs
            if r["course"] == code
        },
    )
    monkeypatch.setattr(learning, "admin", lambda: None)
    with study.app.test_request_context():
        stats = learning.class_view("se")
        assert not stats["items"] and stats["example"]["people"] == 24
        assert len(stats["example"]["items"]) == 3
        assert all(
            v >= 5 for item in stats["example"]["items"] for v in item["paths"].values()
        )


def test_chapter_samples_only_for_current_shared_versions(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "DATA", tmp_path)
    library.setup()
    with common.db("catalog", True) as c:
        library.initialize(c)
        assert set(dict(c.execute("SELECT id,name FROM courses"))) == set(demo.LESSONS)
        assert dict(c.execute("SELECT term,count(*) FROM courses GROUP BY term")) == {
            3: 3,
            4: 5,
            5: 4,
        }
        pages = []
        for i in range(1, 9):
            doc = library.insert(c, "se", f"第 {i} 章", "课件", state="live")
            page = library.index_page(c, doc, "第 1 页", "示例")
            pages.append(page)
            c.execute(
                "INSERT INTO review_cards VALUES(?,?,?)",
                (page, f"第 {i} 章的问题", "示例讲解"),
            )
        for state, owner in [("stopped", ""), ("ready", ""), ("live", "student")]:
            doc = library.insert(c, "se", state, "课件", owner=owner, state=state)
            pid = library.index_page(c, doc, "第 1 页", "其他资料")
            c.execute(
                "INSERT INTO review_cards VALUES(?,?,?)", (pid, "不应展示", "内容")
            )
        c.execute(
            "INSERT INTO teaching_focus VALUES(?,?,?,'admin',1,0)",
            (pages[0], "教师划定", "教师讲解"),
        )
        demo.seed_chapter_focus(c)
        assert {r[0] for r in c.execute("SELECT page FROM teaching_focus")} == set(
            pages
        )
        assert (
            c.execute(
                "SELECT prompt FROM teaching_focus WHERE page=?", (pages[0],)
            ).fetchone()[0]
            == "教师划定"
        )
        c.execute("DELETE FROM teaching_focus WHERE page=?", (pages[-1],))
        demo.seed_chapter_focus(c)
        assert c.execute("SELECT count(*) FROM teaching_focus").fetchone()[0] == 7
