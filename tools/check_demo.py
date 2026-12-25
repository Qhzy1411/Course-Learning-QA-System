"""Build a fresh catalog in a temporary directory, without copying student history."""

import os
import secrets
import getpass
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests


def main():
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(
            ATLAS_PORT="18840",
            ATLAS_DATA=temp,
            NO_PROXY="localhost,127.0.0.1",
        )
        from tools.init_env import PASSWORD_KEYS

        for k in PASSWORD_KEYS:
            os.environ[k] = secrets.token_urlsafe(18)
        os.environ["ATLAS_SHOWCASE"] = "1" if "--showcase" in sys.argv else "0"
        from start import cluster

        key = ""
        if "--catalog" in sys.argv:
            key = (
                os.getenv("ATLAS_COURSE_KEY")
                or getpass.getpass("组内课程密钥：").strip()
            )
            if not key:
                raise SystemExit("需要组内课程密钥")
        os.environ["ATLAS_COURSE_KEY"] = key
        with cluster() as (url, workers):
            http = requests.Session()

            def send(path, d=None):
                r = http.request(
                    "GET" if d is None else "POST",
                    url + "/api/" + path,
                    json=d,
                    timeout=40,
                )
                assert r.ok, (path, r.status_code, r.text[:160])
                return r.json()

            if key:
                for supplied in ("", secrets.token_hex(32)):
                    r = http.post(
                        url + "/api/login",
                        json=dict(
                            user="student",
                            password=os.environ["ATLAS_STUDENT_PASSWORD"],
                            course_key=supplied,
                        ),
                        timeout=5,
                    )
                    assert r.status_code == 401
            send(
                "login",
                dict(
                    user="student",
                    password=os.environ["ATLAS_STUDENT_PASSWORD"],
                    course_key=key,
                ),
            )
            if "--model" in sys.argv:
                assert http.get("http://127.0.0.1:18844/health").json()["loaded"]
                for course, q in [
                    ("cc", "容器编排和操作系统的资源调度有什么联系？"),
                    ("se", "什么是边界值分析？"),
                    ("se", "需求分析包括哪些内容？"),
                    (
                        "ds",
                        "队列有什么特点？"
                        if "--catalog" in sys.argv
                        else "队列采用什么次序？",
                    ),
                    ("se", "考试时间是哪天？"),
                ]:
                    if "--catalog" not in sys.argv and course != "ds":
                        continue
                    t = time.monotonic()
                    a = send(
                        "qa/ask",
                        dict(q=q, course=course, key=uuid.uuid4().hex, mode="ask"),
                    )
                    print(
                        course,
                        a["state"],
                        [(r["name"], r["loc"]) for r in a["refs"]],
                        round(time.monotonic() - t, 3),
                        flush=True,
                    )
                    if "--show" in sys.argv:
                        print(a["answer"], flush=True)
                    if a["state"] == "answered":
                        assert len(send("study/quiz/" + a["id"])["items"]) == 5
                    assert a["state"] == ("missing" if "考试" in q else "answered")
            if "--load" in sys.argv:

                def check(i):
                    t = time.monotonic()
                    res = requests.post(
                        url + "/api/catalog/search",
                        cookies=http.cookies,
                        json={
                            "course": "cc",
                            "q": "容器编排与资源调度"
                            if "--catalog" in sys.argv
                            else "调度器",
                        },
                        timeout=10,
                    )
                    return time.monotonic() - t, res.ok and len(
                        {r["course"] for r in res.json()["refs"]}
                    ) > (1 if "--catalog" in sys.argv else 0)

                print("First request:", check(0))
                with ThreadPoolExecutor(10) as pool:
                    times = sorted(pool.map(check, range(100)))
                print(
                    "P95",
                    round(times[94][0], 3),
                    "s; failures",
                    sum(not ok for _, ok in times),
                )
            if "--browser" in sys.argv:
                if "--model" in sys.argv:
                    os.environ["CHECK_COACH"] = "1"
                Path("local").mkdir(exist_ok=True)
                subprocess.run(
                    [
                        "node",
                        "tests/browser.cjs",
                        url,
                        "full" if "--catalog" in sys.argv else "public",
                    ],
                    check=True,
                )
            if "--failure" in sys.argv:
                workers[3].terminate()
                workers[3].wait(timeout=8)
                import socket

                with socket.socket() as sock:
                    sock.settimeout(2)
                    assert sock.connect_ex(("127.0.0.1", 18844)) != 0
                for mode, state in [("ask", "unavailable"), ("search", "found")]:
                    t = send(
                        "qa/ask",
                        dict(
                            course="ds",
                            q="队列的先进先出特性如何理解？",
                            mode=mode,
                            key=uuid.uuid4().hex,
                        ),
                    )
                    assert t["state"] == state and t["refs"], (mode, t["state"])
                print("Inference offline: degraded answer and direct search passed")


if __name__ == "__main__":
    main()
