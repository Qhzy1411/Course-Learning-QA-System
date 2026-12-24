"""Bootstrap synthetic learners without access to private user content."""

from .common import db, dumps, digest, admin, call
from .lessons import LESSONS, SOURCE
from . import library
from .practice import make

PEOPLE = [f"demo-{i:02d}" for i in range(1, 25)]
DAY = 86400


def seed_materials(c):
    c.execute(
        "CREATE TABLE IF NOT EXISTS examples(course TEXT PRIMARY KEY, doc TEXT UNIQUE)"
    )
    for code, cards in LESSONS.items():
        if c.execute("SELECT 1 FROM examples WHERE course=?", (code,)).fetchone():
            continue
        title = cards[0]["triples"][0][0] + " · 概念与应用"
        if c.execute(
            "SELECT 1 FROM docs WHERE course=? AND title=? AND owner='' AND kind='公开习题'",
            (code, title),
        ).fetchone():
            continue
        doc = library.insert(c, code, title, "公开习题", state="live", source=SOURCE)
        c.execute("INSERT INTO examples VALUES(?,?)", (code, doc))
        c.executemany(
            "INSERT OR IGNORE INTO members VALUES(?,?)", [(u, code) for u in PEOPLE]
        )
        for n, card in enumerate(cards, 1):
            stem = card["topic"] + " · " + card["stem"]
            content = stem + "".join(
                "\n" + key + ". " + v
                for key, v in zip("ABC", card["choices"], strict=True)
            )
            page = library.index_page(c, doc, f"第 {n} 题", content)
            c.execute(
                "INSERT INTO solutions VALUES(?,?,?,?)",
                (page, "单选题", card["answer"], card["fact"]),
            )
            c.execute(
                "INSERT INTO review_cards VALUES(?,?,?)",
                (page, card["question"], card["fact"]),
            )


def examples(c):
    # Initial seed pages only. A replacement with the same title cannot inherit records.
    result = []
    for row in c.execute(
        """SELECT d.id,d.course,d.title,d.kind,d.owner,d.ver,k.term,k.name,p.id page,p.loc,
    r.prompt,r.summary text,d.created FROM examples e JOIN docs d ON d.id=e.doc AND e.course=d.course
    JOIN courses k ON k.id=d.course JOIN pages p ON p.doc=e.doc JOIN review_cards r ON r.page=p.id
    WHERE d.state='live' AND d.owner='' AND d.source=? ORDER BY d.course,p.id""",
        (SOURCE,),
    ):
        result.append(dict(row))
    return result


def plans(refs):
    for ref in refs:
        n = int(ref["loc"].split()[1]) - 1
        for u in ("student", "peer"):
            for i in range(2 if (n == 0 and u == "student") else 1):
                if u == "peer" and n == 0:
                    continue
                key = digest(f"demo/{u}/{ref['id']}/{n}/{i}")[:28]
                ts = (
                    ref["created"]
                    - (11 - 3 * n - 8 * i) * DAY
                    - (ord(ref["course"][1]) % 13) * 123
                )
                text = ref["text"].replace("。", "[1]。")
                yield (
                    u,
                    ref,
                    n,
                    i,
                    ts,
                    dict(
                        id="demo" + key,
                        course=ref["course"],
                        question=ref["prompt"],
                        answer=text,
                        refs=[ref],
                        state="answered",
                    ),
                )


def seed_qa(c, refs):
    for u, ref, n, i, ts, t in plans(refs):
        c.execute(
            """INSERT OR IGNORE INTO tasks(id,user,course,request_key,fingerprint,question,mode,parent,started,state,answer,refs,trace)
          VALUES(?,?,?,?,?,?,'ask','',?,'answered',?,?,?)""",
            (
                t["id"],
                u,
                t["course"],
                t["id"],
                digest(t["question"]),
                t["question"],
                ts,
                t["answer"],
                dumps(t["refs"]),
                t["id"],
            ),
        )


def seed_study(c, refs):
    for u, ref, n, i, ts, t in plans(refs):
        code = t["course"]
        if n == 1 and u == "student" or n == 2 and u == "peer":
            issue = (
                "能否结合一个具体例子说明" + LESSONS[code][n]["topic"] + "的适用场景？"
            )
            reply = (
                "可对照本页练习，先说明判断条件，再尝试改变其中一个条件。" + ref["text"]
                if u == "student"
                else ""
            )
            c.execute(
                "INSERT OR IGNORE INTO feedback VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    t["id"],
                    t["id"],
                    u,
                    code,
                    ref["id"],
                    ref["page"],
                    issue,
                    "保留并说明理由" if reply else "待处理",
                    reply,
                    ts + 2400,
                ),
            )
        if i or n == 2:
            continue
        q = make(t)
        for j in range(2 if n == 0 else 1):
            miss = not j and (n == 0 or u == "peer")
            answers = [
                next(x for x in q[0]["choices"] if x != q[0]["answer"])
                if miss
                else q[0]["answer"],
                q[1]["answer"],
                "",
                "",
                "",
            ]
            grades = ["复习" if miss else "掌握", "掌握", "跳过", "跳过", "跳过"]
            rid = t["id"] + str(j)
            c.execute(
                "INSERT OR IGNORE INTO runs VALUES(?,?,?,?,?,?,?,?)",
                (
                    rid,
                    t["id"],
                    u,
                    dumps([ref["id"]]),
                    dumps(answers),
                    dumps(grades),
                    ts + 300 + j * DAY,
                    rid,
                ),
            )
    for ref in refs:
        code = ref["course"]
        n = int(ref["loc"].split()[1]) - 1
        for i, user in enumerate(PEOPLE + ["student", "peer"]):
            simulated = user in PEOPLE
            if simulated:
                c.execute(
                    "INSERT OR IGNORE INTO participation VALUES(?,?)", (user, code)
                )
                rank = (i * 7 + ord(code[1]) + n * 3) % 24
                # Distinct cohorts. Every displayed path represents at least five people.
                k = list(LESSONS).index(code)
                fixed, still, once = [
                    (7 + k % 3, 5 + k % 2, 5 + (k // 3) % 3),
                    (6 + k % 4, 5 + (k // 2) % 3, 0),
                    (5 + k % 4, 0, 0),
                ][(n + ord(code[0])) % 3]
                outcomes = (
                    ["需巩固", "正确"]
                    if rank < fixed
                    else ["需巩固", "需巩固"]
                    if rank < fixed + still
                    else ["需巩固"]
                    if rank < fixed + still + once
                    else ["正确"]
                )
            else:
                outcomes = [["需巩固", "需巩固"], ["需巩固", "正确"], ["正确"]][
                    (n + (user == "peer")) % 3
                ]
            for j, status in enumerate(outcomes):
                stamp = ref["created"] - (7 - 2 * n - 2 * j) * DAY - i * 117
                token = "demo-" + ref["id"] + "-" + str(n) + "-" + str(j)
                c.execute(
                    "INSERT OR IGNORE INTO work_events VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        user,
                        code,
                        ref["id"],
                        ref["page"],
                        token,
                        stamp,
                        status,
                        1,
                        int(simulated),
                    ),
                )


def seed_chapter_focus(c):
    """One-time simulated teacher decisions for the supplied demo chapters."""
    c.execute("CREATE TABLE IF NOT EXISTS focus_samples(version INTEGER PRIMARY KEY)")
    if not c.execute("INSERT OR IGNORE INTO focus_samples VALUES(2)").rowcount:
        return
    # Preserve previous revisions, edits and explicit removals.
    previous = c.execute("SELECT 1 FROM focus_samples WHERE version=1").fetchone()
    original = {
        ("se", "软件过程", "第 12 页"),
        ("se", "软件过程", "第 14 页"),
        ("se", "软件测试", "第 44 页"),
        ("cc", "云计算服务模式", "幻灯片 3"),
    }

    def add(page, prompt, answer):
        c.execute(
            """INSERT OR IGNORE INTO teaching_focus
            VALUES(?,?,?,'demo-teacher',?,1)""",
            (page["id"], prompt, answer, page["created"]),
        )

    for p in c.execute("""SELECT * FROM (
        SELECT p.id,p.loc,d.created,d.title,d.course,r.prompt,r.summary,
            row_number() OVER (PARTITION BY d.id ORDER BY p.id) AS position
        FROM docs d JOIN pages p ON p.doc=d.id JOIN review_cards r ON r.page=p.id
        WHERE d.state='live' AND d.owner='' AND d.ver=1 AND
        (d.kind='课件' OR (d.course='ml' AND d.title='线性回归与损失函数 · 应用练习'))
        ) WHERE position<=4"""):
        if previous and (p["course"], p["title"], p["loc"]) in original:
            continue
        if p["course"] in LESSONS:
            add(p, p["prompt"], p["summary"])

    # Visual examples need a question tied to the diagram or program on that exact page.
    extras = [
        (
            "ds",
            "数据结构 · 树和二叉树",
            "第 172 页",
            "后继处理",
            "层序遍历二叉树时，怎样确定每个结点所在的层？",
            "根结点入队时记为第 1 层。每次取出队首结点，将它存在的孩子依次入队，并把孩子的层号记为父结点的层号加 1。\n队列先进先出，因此同一层的结点会先于下一层的结点被处理。",
        ),
        (
            "se",
            "软件测试",
            "第 38 页",
            "等价类划分法",
            "黑盒测试有哪些常用的用例设计方法？",
            "等价类划分法按预期处理方式对输入分组，边界值分析法检查分界点及其附近的取值。\n多个条件共同决定结果时可用判定表梳理组合。错误推断法则依据经验补充容易出错的情形。",
        ),
        (
            "se",
            "软件测试",
            "第 50 页",
            "白盒",
            "白盒测试与黑盒测试的用例设计依据有什么区别？",
            "黑盒测试从外部规格出发，检查输入和可观察结果。白盒测试依据程序内部的代码和逻辑结构选择测试用例。\n例如，测试一个含判定的函数时，白盒测试可针对不同分支设计输入，再核对每条分支的执行结果。",
        ),
        (
            "se",
            "软件测试",
            "第 59 页",
            "覆盖准则",
            "满足分支覆盖后，能否断定同时满足条件覆盖？",
            "不能。一个复合判定的整体结果取过真和假，并不保证其中每个基本条件都分别取过真和假。\n分支覆盖可以保证语句覆盖。若同时要求分支覆盖和条件覆盖，应检查分支-条件覆盖。",
        ),
    ]
    for code, title, loc, needle, question, answer in extras:
        page = c.execute(
            """SELECT p.id,d.created FROM docs d JOIN pages p ON p.doc=d.id
            WHERE d.owner='' AND d.state='live' AND d.ver=1 AND d.kind='课件'
            AND d.course=? AND d.title=? AND p.loc=? AND instr(p.body,?)>0""",
            (code, title, loc, needle),
        ).fetchone()
        if page:
            add(page, question, answer)


def register(app, service):
    import os

    if os.getenv("ATLAS_SHOWCASE") != "1":
        return
    if service == "catalog":
        with db("catalog", True) as c:
            seed_materials(c)
            seed_chapter_focus(c)

        @app.get("/internal/examples")
        def manifest():
            admin()
            with db("catalog") as c:
                return {"refs": examples(c)}

        return

    @app.post("/internal/examples")
    def install():
        admin()
        with db(service, True) as c:
            c.execute("CREATE TABLE IF NOT EXISTS demo_imports(id TEXT PRIMARY KEY)")
            if c.execute("SELECT 1 FROM demo_imports WHERE id='v1'").fetchone():
                return {"added": False}
        refs = call("catalog", "/internal/examples")["refs"]
        if not refs:
            return {"added": False}
        with db(service, True) as c:
            if c.execute("INSERT OR IGNORE INTO demo_imports VALUES('v1')").rowcount:
                (seed_qa if service == "qa" else seed_study)(c, refs)
        return {"added": True}
