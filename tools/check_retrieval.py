"""Offline paired retrieval check against an isolated synthetic course."""

import os
from pathlib import Path
import tempfile

PAGES = [
    ("1", "队列是遵循先进先出原则的线性结构，排在最前端的元素先移除。"),
    ("2", "栈遵循后进先出的规则，元素的插入与删除都在栈顶进行。"),
    ("3", "二分查找要求待查序列已经有序，每次比较将查找范围缩小一半。"),
    ("4", "广度优先遍历逐层访问图中的结点，通常用队列保存下一批结点。"),
    ("5", "单链表的结点由数据域和指针域组成，指针指向下一个结点。"),
    (
        "6",
        "本章介绍线性结构的表示与实现。" * 64
        + "哈希冲突是两个不同的关键字经过散列函数后得到相同地址的现象。",
    ),
]
CASES = [
    ("队列的特点是什么", "1", "先进先出"),
    ("先排到的人先离开，这种组织方式叫什么", "1", "先进先出"),
    ("删除最近放入的元素时采用哪种结构", "2", "后进先出"),
    ("二分查找有什么前提", "3", "有序"),
    ("广度优先遍历使用什么结构", "4", "逐层"),
    ("单链表如何连接结点", "5", "指针"),
    ("什么是哈希冲突", "6", "散列函数"),
]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["ATLAS_DATA"] = tmp
        from services import common, library, semantic

        assert common.DATA == Path(tmp)
        library.setup()
        semantic.setup()
        with common.db("catalog", True) as c:
            library.initialize(c)
            doc = library.insert(c, "ds", "示例", "课件", state="live")
            library.index(c, doc, PAGES)
        engine = semantic.Encoder(Path("local/bge"))
        semantic.encoder = engine
        while semantic.batch():
            pass
        for name, encoder in [("词项", None), ("混合", engine)]:
            semantic.encoder = encoder
            count = 0
            with common.db("catalog") as c:
                for question, loc, keyword in CASES:
                    refs = library.search(c, "student", "ds", question)["refs"]
                    hits = [
                        i
                        for i, r in enumerate(refs[:3], 1)
                        if r["loc"] == loc and keyword in r["text"][:420]
                    ]
                    print(name, question, "位置", hits or "未命中")
                    count += bool(hits)
                print(name, "前三条含目标原文", count, "/", len(CASES))
                assert not library.search(c, "student", "ds", "考试时间是哪天")["refs"]
        with common.db("catalog", True) as c:
            library.remove(c, doc)
            assert not library.search(c, "student", "ds", CASES[1][0])["refs"]
        print("缺证与撤回检查通过")


if __name__ == "__main__":
    main()
