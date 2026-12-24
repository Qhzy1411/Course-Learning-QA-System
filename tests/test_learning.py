from pathlib import Path
import pytest
from services import common, library, semantic
from services.learning import summarize


def test_aggregate_suppression():
    bank = {("d", 3): dict(title="原理", loc="1", body="队列")}

    def event(i, outcome="需巩固"):
        return dict(
            user="student-" + str(i),
            doc="d",
            page=3,
            shared=1,
            objective=1,
            outcome=outcome,
        )

    sample = [event(i) for i in range(4)]
    assert not summarize(sample + [event(0)] * 9, bank)
    assert not summarize(
        sample + [dict(event(4), shared=0), dict(event(5), objective=0)], bank
    )
    sample.append(event(4))
    result = summarize(sample + [event(1, "正确")], bank)
    assert result[0]["missed"] == 5 and not result[0]["paths"]
    result = summarize(sample + [event(i, "正确") for i in range(5)], bank)
    assert list(result[0]["paths"].values()) == [5] and "student-" not in str(result)
    assert not summarize(sample, {})


def test_semantic_scope_and_withdrawal(tmp_path, monkeypatch):
    folder = Path("local/bge")
    if not (folder / "model.onnx").is_file():
        pytest.skip("需要本机 BGE 权重")
    monkeypatch.setattr(common, "DATA", tmp_path)
    monkeypatch.setattr(semantic, "encoder", semantic.Encoder(folder))
    library.setup()
    semantic.setup()
    with common.db("catalog", True) as c:
        library.initialize(c)
        d = library.insert(c, "ds", "结构", "课件", state="live")
        other = library.insert(c, "ds", "隐私", "笔记", owner="peer", state="live")
        library.index(
            c, d, [("1", "队列是遵循先进先出原则的线性结构，排在最前端的元素先移除。")]
        )
        library.index(c, other, [("1", "先排到的人先离开，这种组织方式叫什么？")])
    while semantic.batch():
        pass
    with common.db("catalog", True) as c:
        q = "先排到的人先离开，这种组织方式叫什么"
        assert not library.ranked(c, {d: {}}, q)
        refs = library.search(c, "student", "ds", q)["refs"]
        assert [r["id"] for r in refs] == [d] and refs[0]["match"] == "语义"
        assert not library.search(c, "student", "ds", "考试日期")["refs"]
        library.remove(c, d)
        assert not library.search(c, "student", "ds", q)["refs"]
        assert c.execute("SELECT count(*) FROM bge_v1").fetchone()[0] == 1
