"""Classroom load tests, only against a fresh local five-process cluster."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
import json
import math
import os
import random
import re
from pathlib import Path
import secrets
import sqlite3
from statistics import median
import tempfile
import threading
import time

import requests
from werkzeug.security import generate_password_hash

LEVELS = (10, 51, 102, 150, 500)
ROUNDS = 10
COURSES = ("cc", "os", "db")
QUESTION = "容器资源调度与数据库事务恢复"
TEXT = "任务处理器调度与资源分配。云端数据库事务提交异常时需要检查日志恢复策略。容器编排涉及资源调度。"


def wave(pool, users, operation):
    """One simultaneous attempt per distinct student. Never retry a failed sample."""
    ready = threading.Barrier(users, timeout=30)

    def run(index):
        ready.wait()
        start = time.perf_counter()
        try:
            outcome = operation(index)
        except requests.Timeout:
            outcome = "timeout"
        except requests.RequestException:
            outcome = "transport_error"
        except (KeyError, TypeError, ValueError):
            outcome = "invalid_response"
        return start, time.perf_counter(), outcome

    return list(pool.map(run, range(users)))


def summarize(samples):
    durations = sorted(end - start for start, end, _ in samples)
    n = len(samples)
    counts = Counter(outcome for _, _, outcome in samples)
    active = peak = 0
    for _, delta in sorted(
        event for start, end, _ in samples for event in ((start, 1), (end, -1))
    ):
        active += delta
        peak = max(active, peak)
    wall = max(e for _, e, _ in samples) - min(s for s, _, _ in samples)
    p95 = durations[math.ceil(n * 0.95) - 1]
    return dict(
        requests=n,
        peak=peak,
        median_ms=round(1000 * median(durations), 2),
        p95_ms=round(1000 * p95, 2),
        p99_ms=round(1000 * durations[math.ceil(n * 0.99) - 1], 2),
        max_ms=round(1000 * durations[-1], 2),
        rps=round(n / wall, 2),
        outcomes=dict(sorted(counts.items())),
    )


def meets_target(samples):
    durations = sorted(end - start for start, end, _ in samples)
    return durations[math.ceil(len(samples) * 0.95) - 1] <= 3 and sum(
        outcome != "ok" for _, _, outcome in samples
    ) * 100 <= len(samples)


def prepare(root, users, distinct=False):
    from services import library
    from services.common import digest, now

    # Fixture for students who are already signed in. Use only the temporary database.
    names = [f"load{i}" for i in range(users)]
    password = secrets.token_urlsafe(20)
    hashed = generate_password_hash(password)
    cookies = [secrets.token_urlsafe(32) for _ in names]
    with closing(sqlite3.connect(root / "gateway.sqlite")) as c, c:
        c.executemany(
            "INSERT INTO users VALUES(?,?,?)", [(u, "student", hashed) for u in names]
        )
        c.executemany(
            "INSERT INTO sessions VALUES(?,?,?)",
            [
                (digest(cookie), user, now() + 3600)
                for user, cookie in zip(names, cookies, strict=True)
            ],
        )
    documents = []
    with closing(sqlite3.connect(root / "catalog.sqlite")) as c, c:
        c.executemany(
            "INSERT INTO members VALUES(?,?)",
            [(u, course) for u in names for course in COURSES],
        )
        for i in range(20):
            doc = library.insert(c, "cc", f"样本 {i}", "课件", state="live")
            documents.append(doc)
            library.index(
                c,
                doc,
                [
                    (
                        f"第 {n + 1} 页",
                        (
                            f"案例 LAB{i * 25 + n:04d}："
                            if distinct
                            else f"案例 {i}-{n}："
                        )
                        + TEXT,
                    )
                    for n in range(25)
                ],
            )
    return names, password, cookies, documents


def layout(root, documents, cross):
    with closing(sqlite3.connect(root / "catalog.sqlite")) as c, c:
        c.executemany(
            "UPDATE docs SET course=? WHERE id=?",
            [
                (COURSES[i % 3] if cross else "cc", doc)
                for i, doc in enumerate(documents)
            ],
        )
        return {
            (doc, loc): (course, text)
            for doc, loc, course, text in c.execute(
                "SELECT d.id,p.loc,d.course,p.body FROM docs d JOIN pages p ON p.doc=d.id WHERE d.id IN ("
                + ",".join("?" for _ in documents)
                + ")",
                documents,
            )
        }


def check_refs(refs, expected, sources):
    return {r["course"] for r in refs} == expected and all(
        r["ver"] == 1 and sources.get((r["id"], r["loc"])) == (r["course"], r["text"])
        for r in refs
    )


def wait_index(root, docs):
    end = time.monotonic() + 120
    with closing(sqlite3.connect(root / "catalog.sqlite")) as c:
        while time.monotonic() < end:
            row = c.execute(
                "SELECT COUNT(DISTINCT p.id) FROM bge_v1 b JOIN pages p ON p.id=b.page WHERE p.doc IN ("
                + ",".join("?" for _ in docs)
                + ")",
                docs,
            ).fetchone()
            if row[0] == 500:
                return
            time.sleep(0.5)
    raise RuntimeError("BGE index incomplete: check the local model installation")


def report(profile, scenario, users, samples, **details):
    print(
        json.dumps(
            dict(
                profile=profile,
                scenario=scenario,
                users=users,
                **summarize(samples),
                **details,
            ),
            ensure_ascii=False,
        ),
        flush=True,
    )


def benchmark(url, root, profile, stack, poll=False):
    names, password, cookies, docs = prepare(root, max(LEVELS), profile == "distinct")

    # Keep one independent cookie jar and connection pool per simulated client.
    # Opening a new TCP socket for every lookup exhausts local ephemeral ports.
    clients = [stack.enter_context(requests.Session()) for _ in names]
    for client in clients:
        client.trust_env = False

    def post(i, path, body):
        return clients[i].post(
            url + "/api/" + path,
            json=body,
            timeout=(5, 40),
            headers={"X-Active-Account": names[i]},
            cookies={"atlas": cookies[i]},
            allow_redirects=False,
        )

    if profile != "lexical":
        wait_index(root, docs)
    if profile in ("classroom", "distinct"):
        if not requests.get(
            f"http://127.0.0.1:{int(os.environ['ATLAS_PORT']) + 4}/health", timeout=5
        ).json()["loaded"]:
            raise RuntimeError("Qwen model unavailable")
        sources = layout(root, docs, False)

        questions = [
            "容器编排涉及什么调度？",
            "任务处理器调度与什么分配有关？",
            "数据库事务提交异常时需要检查什么策略？",
            "云端数据库的事务恢复要检查什么？",
            "什么涉及资源调度？",
            "容器编排和资源调度有什么联系？",
            "任务处理器涉及哪两项资源管理工作？",
            "日志恢复策略应在什么情况下检查？",
        ]

        def login(i):
            r = requests.post(
                url + "/api/login",
                json=dict(user=names[i], password=password),
                headers={"Connection": "close"},
                timeout=(10, 100),
                allow_redirects=False,
            )
            if r.status_code != 200:
                return f"http_{r.status_code}"
            if r.json()["user"] != names[i] or "atlas" not in r.cookies:
                return "invalid_login"
            cookies[i] = r.cookies["atlas"]
            return "ok"

        def exercise(pool, size, label, prompts):
            tasks = {}

            def ask(i):
                question = prompts[i % len(prompts)]
                res = post(
                    i,
                    "qa/ask",
                    dict(
                        q=question, course="cc", mode="ask", key=secrets.token_hex(16)
                    ),
                )
                if res.status_code != 200:
                    return f"http_{res.status_code}"
                t = res.json()
                if t["question"] != question or not check_refs(
                    t["refs"], {"cc"}, sources
                ):
                    return "invalid_refs"
                tasks[i] = t["id"]
                return t["state"]

            first = wave(pool, size, ask)
            report(profile, label + "-submit", size, first)
            pending = set(tasks.values())
            if len(pending) != size:
                return False
            reads = Counter()
            lock = threading.Lock()
            # Observe the isolated task table without imposing artificial polling traffic.
            # Always verify the final answer through the authenticated HTTP interface.
            deadline = time.monotonic() + 3600
            checkpoint = 0
            with closing(sqlite3.connect(root / "qa.sqlite")) as c:
                while not poll and time.monotonic() < deadline:
                    remaining = c.execute(
                        "SELECT count(*) FROM tasks WHERE state IN ('queued','running')"
                    ).fetchone()[0]
                    if time.monotonic() >= checkpoint:
                        print("remaining", remaining, flush=True)
                        checkpoint = time.monotonic() + 60
                    if not remaining:
                        break
                    time.sleep(0.5)

            def fetch(i):
                return clients[i].get(
                    url + "/api/qa/task/" + tasks[i],
                    headers={"X-Active-Account": names[i]},
                    cookies={"atlas": cookies[i]},
                    timeout=(10, 40),
                )

            def verify(i):
                delay = 1.5
                if poll and first[i][2] == "queued":
                    while time.monotonic() < deadline:
                        time.sleep(delay + random.random())
                        res = fetch(i)
                        if res.status_code != 200:
                            return f"poll_http_{res.status_code}"
                        task = res.json()
                        if (
                            task["id"] != tasks[i]
                            or task["question"] != prompts[i % len(prompts)]
                        ):
                            return "poll_mismatch"
                        with lock:
                            reads["polls"] += 1
                        if task["state"] not in ("queued", "running"):
                            break
                        delay = min(15, delay * 1.6)
                    else:
                        return "poll_timeout"
                else:
                    res = fetch(i)
                if res.status_code != 200:
                    return f"http_{res.status_code}"
                t = res.json()
                if (
                    t["id"] != tasks[i]
                    or t["question"] != prompts[i % len(prompts)]
                    or not check_refs(t["refs"], {"cc"}, sources)
                ):
                    return "invalid_refs"
                if profile == "distinct" and not any(
                    f"LAB{i:04d}" in r["text"] for r in t["refs"]
                ):
                    return "wrong_case"
                if t["state"] == "answered" and not t["answer"].strip():
                    return "empty_answer"
                if t["state"] == "answered":
                    citations = [int(n) for n in re.findall(r"\[(\d+)\]", t["answer"])]
                    if not citations or not all(
                        1 <= n <= len(t["refs"]) for n in citations
                    ):
                        return "invalid_citation"
                    if profile == "distinct":
                        with lock:
                            if any(
                                f"LAB{i:04d}" in t["refs"][n - 1]["text"]
                                for n in citations
                            ):
                                reads["cited_case"] += 1
                            if "资源调度" in t["answer"]:
                                reads["contains_term"] += 1
                return t["state"]

            end = wave(pool, size, verify)
            report(
                profile,
                label + "-read",
                size,
                end,
                polling=poll,
                checks=dict(reads),
                elapsed_s=round(max(r[1] for r in end) - min(r[0] for r in first), 2),
            )
            return all(r[2] == "answered" for r in end)

        with ThreadPoolExecutor(max(LEVELS)) as pool:
            if profile == "distinct":
                return exercise(
                    pool,
                    500,
                    "distinct",
                    [f"案例 LAB{i:04d} 中，容器编排涉及什么调度？" for i in range(500)],
                )
            logins = wave(pool, 500, login)
            report(profile, "login", 500, logins)
            passed = all(r[2] == "ok" for r in logins)
            for n, idx in [(51, 0), (102, 1), (500, 2)]:
                passed &= exercise(pool, n, "same", [questions[idx]])
            passed &= exercise(pool, 500, "mixed", questions)
        return passed

    passed = True
    for cross in (False, True):
        sources = layout(root, docs, cross)
        expected = set(COURSES) if cross else {"cc"}

        def search(i):
            if profile == "search":
                response = post(
                    i,
                    "qa/ask",
                    dict(
                        course="cc",
                        q=QUESTION,
                        mode="search",
                        key=secrets.token_hex(16),
                    ),
                )
            else:
                response = post(i, "catalog/search", dict(course="cc", q=QUESTION))
            if response.status_code != 200:
                return f"http_{response.status_code}"
            result = response.json()
            if profile == "search" and (
                result["state"] != "found"
                or result["question"] != QUESTION
                or not result["id"]
            ):
                return "invalid_task"
            refs = result["refs"]
            if not check_refs(refs, expected, sources):
                return "invalid_refs"
            if profile in ("hybrid", "search") and not any(
                "语义" in r["match"] for r in refs
            ):
                return "semantic_fallback"
            return "ok"

        scenario = "cross" if cross else "single"
        with ThreadPoolExecutor(max(LEVELS)) as pool:
            warm = wave(pool, 1, search)
            report(profile, scenario + "-warmup", 1, warm)
            if warm[0][2] != "ok":
                raise RuntimeError("Invalid warm-up response")
            for size in (*LEVELS, 10):
                samples = [
                    row for _ in range(ROUNDS) for row in wave(pool, size, search)
                ]
                ok = meets_target(samples)
                report(profile, scenario, size, samples, target=ok)
                passed &= ok
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        choices=("lexical", "hybrid", "search", "classroom", "distinct"),
        default="lexical",
    )
    parser.add_argument(
        "--poll",
        action="store_true",
        help="Query queued tasks over HTTP with browser-style backoff",
    )
    args = parser.parse_args()
    profile = args.profile
    if args.poll and profile not in ("classroom", "distinct"):
        parser.error("--poll requires classroom or distinct")
    from tools.init_env import PASSWORD_KEYS

    for k in PASSWORD_KEYS:
        os.environ[k] = secrets.token_urlsafe(18)
    # Ignore Compose service overrides: a load test is strictly loopback-only.
    for name in ("MODEL", "CATALOG", "QA", "STUDY", "GATEWAY"):
        os.environ.pop("ATLAS_URL_" + name, None)
    for key in ("ATLAS_NO_MODEL", "ATLAS_NO_BGE"):
        os.environ.pop(key, None)
    if profile == "lexical":
        os.environ["ATLAS_NO_MODEL"] = "1"
    with tempfile.TemporaryDirectory(prefix="atlas-load-") as temp:
        os.environ.update(
            ATLAS_PORT="19850" if profile == "distinct" else "19750",
            ATLAS_DATA=temp,
            ATLAS_SHOWCASE="0",
            ATLAS_COURSE_KEY="",
            NO_PROXY="localhost,127.0.0.1",
            ATLAS_BIND="127.0.0.1",
        )
        from start import cluster

        with cluster() as (url, _), ExitStack() as stack:
            if not benchmark(url, Path(temp) / "public", profile, stack, args.poll):
                raise SystemExit("One or more classroom checks missed the target")


if __name__ == "__main__":
    main()
