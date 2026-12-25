import re

from .recent import RecentResults

from .ordering import arrange
from .common import digest, now, one, rows, schema, uid

TERMS = ["大一上", "大一下", "大二上", "大二下", "大三上", "大三下", "大四上", "大四下"]
GROUPS = {
    5: "cc云计算 se软件工程 cv图像处理与机器视觉 fa形式语言与自动机",
    4: "os操作系统 nt计算机网络 al算法设计与分析 ml机器学习 as汇编语言",
    3: "ds数据结构与算法 db数据库 cp计算机组成原理",
}
KINDS = ["课件", "电子教材", "作业", "公开习题", "笔记"]


def initialize(c):
    for term, text in GROUPS.items():
        for i, entry in enumerate(text.split()):
            key = entry[:2]
            c.execute(
                "INSERT OR IGNORE INTO courses VALUES(?,?,?,?)",
                (key, entry[2:], term, i),
            )
            for user in ["student", "peer", "admin"]:
                c.execute("INSERT OR IGNORE INTO members VALUES(?,?)", (user, key))


def setup():
    schema(
        "catalog",
        """
 CREATE TABLE IF NOT EXISTS previews(user TEXT,doc TEXT,PRIMARY KEY(user,doc));
 CREATE TABLE IF NOT EXISTS courses(id TEXT PRIMARY KEY,name TEXT,term INTEGER,seq INTEGER);
 CREATE TABLE IF NOT EXISTS members(user TEXT,course TEXT,PRIMARY KEY(user,course));
 CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY,course TEXT REFERENCES courses(id),owner TEXT,title TEXT,kind TEXT,ver INTEGER,family TEXT,state TEXT,created INT,source TEXT,ext TEXT,checksum TEXT,raw BLOB,reason TEXT DEFAULT '',UNIQUE(family,ver));
 CREATE UNIQUE INDEX IF NOT EXISTS single_current ON docs(family) WHERE state='live';
 CREATE UNIQUE INDEX IF NOT EXISTS unique_title ON docs(course,owner,kind,title) WHERE state='live';
 CREATE TABLE IF NOT EXISTS lesson_order(family TEXT PRIMARY KEY,chapter INTEGER NOT NULL,part INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY,doc TEXT,time INT,result TEXT);
 CREATE TABLE IF NOT EXISTS events(time INT,trace TEXT,actor TEXT,doc TEXT,action TEXT,note TEXT);
 CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY,doc TEXT,loc TEXT,body TEXT);
 CREATE TABLE IF NOT EXISTS solutions(page INTEGER PRIMARY KEY REFERENCES pages(id) ON DELETE CASCADE,kind TEXT NOT NULL,answer TEXT NOT NULL,explanation TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS teaching_focus(page INTEGER PRIMARY KEY REFERENCES pages(id) ON DELETE CASCADE,prompt TEXT NOT NULL,summary TEXT NOT NULL,actor TEXT NOT NULL,updated INTEGER NOT NULL,sample INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS review_cards(page INTEGER PRIMARY KEY REFERENCES pages(id) ON DELETE CASCADE,prompt TEXT NOT NULL,summary TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS visuals(page INTEGER PRIMARY KEY REFERENCES pages(id) ON DELETE CASCADE,format TEXT NOT NULL,image BLOB NOT NULL);
 CREATE TABLE IF NOT EXISTS rendering(doc TEXT PRIMARY KEY REFERENCES docs(id), file BLOB NOT NULL);
 CREATE INDEX IF NOT EXISTS doc_pages ON pages(doc);
 CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(tokens);
 """,
    )


def membership(c, user, course):
    return one(
        c,
        "SELECT c.* FROM courses c JOIN members m ON c.id=m.course WHERE user=? AND c.id=?",
        user,
        course,
    )


def valid(c, user):
    return arrange(
        rows(
            c,
            "SELECT d.id,d.course,d.title,d.kind,d.ext,d.ver,d.owner,d.family,d.source,d.created,k.name,k.term,o.chapter,o.part,CASE WHEN d.kind IN ('作业','公开习题') THEN (SELECT count(*) FROM pages p JOIN solutions s ON p.id=s.page WHERE p.doc=d.id) ELSE 0 END AS problem_count FROM docs d LEFT JOIN lesson_order o ON o.family=d.family JOIN courses k ON d.course=k.id JOIN members m ON m.course=k.id WHERE m.user=? AND (owner='' OR owner=?) AND state='live'",
            user,
            user,
        ),
        KINDS,
    )


def stamp(items):
    return digest("|".join(sorted(d["id"] for d in items)))


def clean(s):
    return re.sub(r"(?<=[一-龥])\s+(?=[一-龥])", "", s.lower())


def tokens(text):
    result = []
    for term in re.findall("[a-z0-9_]{2,}|[一-龥]+", clean(text)):
        if term.isascii():
            result.append(term[:36])
        else:
            result.extend(term[i : i + 2] for i in range(len(term) - 1))
    return result


def index(c, doc, pages):
    for loc, text in pages:
        index_page(c, doc, loc, text)


def index_page(c, doc, loc, text):
    pid = c.execute(
        "INSERT INTO pages(doc,loc,body) VALUES(?,?,?)", (doc, loc, text)
    ).lastrowid
    c.execute(
        "INSERT INTO terms(rowid,tokens) VALUES(?,?)", (pid, " ".join(tokens(text)))
    )
    return pid


def remove(c, doc):
    c.execute(
        "DELETE FROM terms WHERE rowid IN (SELECT id FROM pages WHERE doc=?)", (doc,)
    )
    c.execute("DELETE FROM rendering WHERE doc=?", (doc,))
    c.execute("DELETE FROM pages WHERE doc=?", (doc,))
    c.execute("UPDATE docs SET state='withdrawn',raw=NULL WHERE id=?", (doc,))


def insert(
    c,
    course,
    title,
    kind,
    owner="",
    family=None,
    ext="txt",
    raw=None,
    source="",
    state="pending",
):
    doc = uid()
    family = family or doc
    ver = c.execute(
        "SELECT coalesce(max(ver),0)+1 FROM docs WHERE family=?", (family,)
    ).fetchone()[0]
    import hashlib

    c.execute(
        "INSERT INTO docs(id,course,owner,title,kind,ver,family,state,created,source,ext,checksum,raw) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            doc,
            course,
            owner,
            title,
            kind,
            ver,
            family,
            state,
            now(),
            source,
            ext,
            hashlib.sha256(raw or b"").hexdigest(),
            raw,
        ),
    )
    return doc


POLICY = re.compile("考试|期末|作业|提交|评分|截止|学分|通知|考勤|上课时间|交到|补交")
STOP = set(
    "什么 如何 为什么 可以 哪些 区别 关系 这个 时候 怎么 怎么样 软件 解释 问题 系统 说明 一个 能否 是否 有什 么是 哪个 什么 举例 意思".split()
)


def ranked(c, scope, q, limit=3):
    if not scope:
        return []
    pieces = [
        w
        for w in dict.fromkeys(
            tokens(
                re.sub(
                    "什么|怎样|如何|为何|为什么|请问|能否|解释|是否|可以|哪些|的|吗|了",
                    " ",
                    q,
                )
            )
        )
        if w not in STOP
    ][:40]
    if not pieces:
        pieces = list(dict.fromkeys(tokens(q)))[:8]
    if not pieces:
        return []
    ids = ",".join("?" for _ in scope)
    expr = " OR ".join('"' + w + '"' for w in pieces)
    hits = rows(
        c,
        f"""SELECT p.*,bm25(terms) score FROM terms JOIN pages p ON p.id=terms.rowid
 WHERE terms MATCH ? AND doc IN ({ids}) ORDER BY score LIMIT 45""",
        expr,
        *scope,
    )
    for h in hits:
        t = clean(h["body"])
        coverage = sum(w in t for w in pieces)
        h["score"] = (
            -h["score"] + 1.8 * coverage + sum(w in t[:45] for w in pieces) * 1.3
        )
        h["score"] += min(1, len(t) / 90) * 5 - 6 * (len(t) < 30)
        h["hits"] = coverage
    best = []
    seen = set()
    for h in sorted(hits, key=lambda x: -x["score"]):
        if h["hits"] < max(1, min(3, len(pieces) // 4)):
            continue
        if h["body"] in seen or len(h["body"]) < 8:
            continue
        seen.add(h["body"])
        body = h["body"]
        start = max(
            0,
            min([body.lower().find(w) for w in pieces if w in body.lower()] or [0])
            - 120,
        )
        best.append(
            {
                **scope[h["doc"]],
                "page": h["id"],
                "loc": h["loc"],
                "text": body[start : start + 620],
            }
        )
        if len(best) == limit:
            break
    return best


BRIDGES = {
    "cc": [
        ("资源调度|虚拟机|计算资源|调度算法", "os", "处理器调度 资源分配"),
        ("网络延迟|网络时延|带宽", "nt", "时延 latency delay"),
        ("事务|数据库|日志恢复", "db", "事务 数据库 恢复"),
    ],
    "cv": [("模型|训练|测试集|分类", "ml", "分类 训练 测试集")],
    "al": [("队列|广度优先|图遍历|复杂度|递归", "ds", "队列 广度优先 递归")],
    "as": [("寄存器|寻址|存储器", "cp", "寄存器 存储器 地址")],
    "se": [("网络时延|分布式|远程调用", "nt", "传输 TCP 延迟 delay")],
}


shared_search = RecentResults(seconds=15)


def search(c, user, key, q, *, reuse=False):
    course = membership(c, user, key)
    if reuse:
        # A fresh authorization query is cheaper than loading, sorting and
        # counting exercises in every document on a cache hit.
        scope = c.execute(
            """SELECT d.id,d.course,k.term,d.owner FROM docs d
            JOIN members m ON m.course=d.course JOIN courses k ON k.id=m.course
            WHERE m.user=? AND (d.owner='' OR d.owner=?) AND d.state='live'
            ORDER BY d.id""",
            (user, user),
        ).fetchall()
        if all(not d["owner"] for d in scope):
            from .semantic import encoder

            token = digest(
                str((key, course["term"], q, list(map(tuple, scope)), bool(encoder)))
            )
            hits = shared_search.get(token)
            if hits is not None:
                return hits
            result = _search(c, course, valid(c, user), key, q)
            if result["refs"]:
                shared_search.put(token, result)
            return result
    return _search(c, course, valid(c, user), key, q)


def _search(c, course, all_docs, key, q):
    policy = bool(POLICY.search(q))
    candidates = [
        d
        for d in all_docs
        if d["term"] <= course["term"]
        and (
            d["source"] != "知行 · 自编概念与应用练习"
            or re.search("练习|习题|题面", q)
            or not any(
                x["course"] == d["course"]
                and x["source"] != "知行 · 自编概念与应用练习"
                and not x["owner"]
                for x in all_docs
            )
        )
        and (
            d["kind"] not in ("作业", "公开习题")
            or re.search("练习|题面|习题|这道题", q)
            or (
                d["kind"] == "公开习题"
                and not any(
                    x["course"] == d["course"] and x["kind"] in ("课件", "电子教材")
                    for x in all_docs
                )
            )
        )
        and not (policy and (d["owner"] or d["kind"] != "课件"))
    ]
    topic = (
        q.replace(course["name"], " ")
        if len(q.replace(course["name"], "").strip(" ？?是什么如何的")) >= 2
        else q
    )
    from .semantic import fuse

    scope = {d["id"]: d for d in candidates if d["course"] == key}
    main = ranked(c, scope, topic, 8 if policy else 12)
    if not policy:
        definition = re.fullmatch(
            r"(?:请问[，, ]*)?(?:什么是(.+?)|(.+?)是什么)[？?。 ]*", topic
        )
        if definition:
            subject = clean(definition[1] or definition[2])
            main.sort(
                key=lambda h: not (
                    subject in clean(h["text"].splitlines()[0]) and len(h["text"]) >= 60
                )
            )
        main = fuse(c, scope, topic, main, 3)[:3]
    if policy:
        words = POLICY.findall(q)
        main = [r for r in main if any(w in r["text"] for w in words)][:4]
    hits = list(main)
    if main and not policy:
        for cond, other, terms in BRIDGES.get(key, []):
            if re.search(cond, q):
                hits += ranked(
                    c,
                    {d["id"]: d for d in candidates if d["course"] == other},
                    terms,
                    1,
                )
                if len(hits) >= len(main) + 2:
                    break
        if len(main) == len(hits) and re.search("关联|结合|比较|跨课|联系|对比", q):
            hits += ranked(
                c, {d["id"]: d for d in candidates if d["name"] != course["name"]}, q, 2
            )
    for r in hits:
        r.setdefault("match", "关键词")
        r["role"] = (
            "主课依据"
            if r["course"] == key
            else "关联原理 · " + r["name"] + "，用于对照本课概念"
        )
    return {
        "refs": hits,
        "stamp": stamp(all_docs),
        "versions": {
            k: stamp([d for d in all_docs if d["course"] == k])
            for k in {key} | {r["course"] for r in hits}
        },
    }
