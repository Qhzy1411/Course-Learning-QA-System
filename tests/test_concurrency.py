"""The benchmark must count outcomes separately from HTTP successes."""

import pytest
from services.recent import RecentResults
from tools.load_test import check_refs, meets_target, summarize


def test_percentiles_and_actual_peak():
    times = [(i, i + 1, "ok") for i in range(95)] + [(95, 99, "timeout")] * 5
    result = summarize(times)
    assert result["peak"] == 5 and result["p95_ms"] == 1000 and result["p99_ms"] == 4000
    assert result["outcomes"] == {"ok": 95, "timeout": 5}
    assert not meets_target(times)
    assert meets_target([(0, 3, "ok")] * 99 + [(0, 4, "invalid_refs")])
    assert not meets_target([(0, 3.001, "ok")] * 100)


def test_check_course_and_text():
    refs = [dict(course="cc", ver=1, loc="1", id="x", text="课程原句")]
    sources = {("x", "1"): ("cc", "课程原句")}
    assert check_refs(refs, {"cc"}, sources)
    assert not check_refs(refs, {"cc", "db"}, sources)
    assert not check_refs([dict(refs[0], text="错误片段")], {"cc"}, sources)


def test_results_expire_and_evict(monkeypatch):
    now = [1]
    monkeypatch.setattr("services.recent.time.monotonic", lambda: now[0])
    store = RecentResults(seconds=2, limit=2)
    for i in range(3):
        store.put(i, i + 1)
    assert store.get(0) is None and store.get(1) == 2
    now[0] = 3
    assert store.get(1) is None and store.get(2) is None


def test_account_budget_isolated(monkeypatch):
    from tools.init_env import PASSWORD_KEYS

    for k in PASSWORD_KEYS:
        monkeypatch.setenv(k, "test-account-123456")
    from services import gateway, common

    monkeypatch.setattr(gateway, "recent", {})
    for _ in range(25):
        gateway.reserve_login("a")
    with pytest.raises(common.Problem) as limit:
        gateway.reserve_login("a")
    assert limit.value.status == 429
    gateway.reserve_login("b")
    assert len(gateway.recent["b"]) == 1


@pytest.mark.parametrize(
    "private,followup,expected", [(False, False, 1), (True, False, 2), (False, True, 2)]
)
def test_generation_reuse(private, followup, expected, monkeypatch):
    from services import qa

    calls = []
    monkeypatch.setattr(qa, "reuse_answers", RecentResults())

    def answer(q, refs):
        calls.append(q)
        return "answered", "原文[1]"

    monkeypatch.setattr(qa.breaker, "answer", answer)
    refs = [dict(id="v1", owner="student" if private else "")]
    for _ in range(2):
        qa.generate("问题", refs, shared=not followup, background=True)
    assert len(calls) == expected
    qa.generate("问题", [dict(id="v2", owner="")], shared=True, background=True)
    assert len(calls) == expected + 1
