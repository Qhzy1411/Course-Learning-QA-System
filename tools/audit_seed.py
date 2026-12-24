"""Check aggregate counts and high-risk patterns. Never print source text."""

import re

from services.common import db


def inspect():
    bad = re.compile(
        r"考题|真题|历年|往年|试卷|题库|期末|考试|(?<!生命周)期中|复习|回忆|笔记|[0-9]{8,}|学号|姓名|手机|身份证|[\w.-]+@[\w.-]+\.\w+|微信|QQ群|平时成绩|签到|班级群|联系方式|[A-Z]:\\Users|密码[:：]",
        re.I,
    )
    with db("catalog") as c:
        counts = c.execute(
            "SELECT kind,count(distinct doc),count(*) FROM docs d JOIN pages p ON p.doc=d.id WHERE owner='' AND state='live' GROUP BY kind"
        ).fetchall()
        print([tuple(x) for x in counts])
        invalid = 0
        for d in c.execute(
            "SELECT d.kind,d.title,d.source,p.body FROM docs d JOIN pages p ON p.doc=d.id WHERE owner='' AND state='live'"
        ):
            if d["kind"] not in ("课件", "作业", "公开习题", "电子教材") or bad.search(
                re.sub(r"\s", "", " ".join(d))
            ):
                invalid += 1
        for row in c.execute("""SELECT s.answer,s.explanation FROM solutions s JOIN pages p ON p.id=s.page JOIN docs d ON p.doc=d.id WHERE d.owner='' AND d.state='live'
        UNION ALL SELECT r.prompt,r.summary FROM review_cards r JOIN pages p ON p.id=r.page JOIN docs d ON p.doc=d.id WHERE d.owner='' AND d.state='live'"""):
            if bad.search(re.sub(r"\s", "", " ".join(row))):
                invalid += 1
        print(
            "可读资料覆盖课程数",
            c.execute(
                "SELECT count(distinct course) FROM docs WHERE owner='' AND state='live'"
            ).fetchone()[0],
        )
        print("需人工排查的片段数", invalid)
        if invalid:
            raise ValueError("检查发现风险，禁止分发")


if __name__ == "__main__":
    inspect()
