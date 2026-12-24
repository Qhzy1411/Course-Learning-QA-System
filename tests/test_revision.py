from services import revision


def test_signals_select_one_card_and_merge_sources(monkeypatch):
    import pytest

    np = pytest.importorskip("numpy")
    doc = dict(kind="课件", owner="")
    page = dict(
        id=1,
        loc="第 1 页",
        prompt="如何设计边界值测试？",
        summary="边界值分析关注分界点。",
        focus=None,
    )
    other = dict(page, id=2, prompt="什么是软件设计？", summary="设计按层次细化。")
    docs = [(doc, [page, other])]
    assert not revision.select_cards(docs, [])[0]["outline"]

    def encode(texts):
        return np.asarray(
            [[1.0, 0.0] if "边界值" in text else [0.0, 1.0] for text in texts]
        )

    monkeypatch.setattr(revision, "vectors", encode)
    signals = [
        dict(kind=k, text="边界值分析有什么作用？") for k in ("我的问答", "错题")
    ]
    (result,) = revision.select_cards(docs, signals)[0]["outline"]
    assert result["ai"] and result["sources"] == ["我的问答", "错题"]
    page.update(focus="判断边界", explanation="教师说明", sample=0)
    (result,) = revision.select_cards(docs, signals)[0]["outline"]
    assert result["summary"] == "教师说明" and result["sources"][0] == "教师划重点"
    page.update(focus=None)
    assert not revision.select_cards(docs, [dict(kind="错题", text="课程如何分组？")])[
        0
    ]["outline"]
    monkeypatch.setattr(revision, "vectors", lambda _: None)
    assert not revision.select_cards(docs, signals)[0]["outline"]
