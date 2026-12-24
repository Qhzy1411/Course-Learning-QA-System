"""Fixed QR-07/10 workload. Separate temporary databases and ten distinct users."""

import os
import secrets
import sqlite3
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from statistics import median

import requests
from werkzeug.security import generate_password_hash


def measure():
    os.environ.update(
        ATLAS_PORT="19750",
        ATLAS_COURSE_KEY="",
        ATLAS_NO_MODEL="1",
        NO_PROXY="localhost,127.0.0.1",
    )
    from tools.init_env import PASSWORD_KEYS

    for k in PASSWORD_KEYS:
        os.environ[k] = secrets.token_urlsafe(18)
    from services import library
    from start import cluster

    with tempfile.TemporaryDirectory() as temp:
        os.environ["ATLAS_DATA"] = temp
        with cluster() as (url, _):
            password = secrets.token_urlsafe(18)
            members = ["load%d" % i for i in range(10)]
            with closing(
                sqlite3.connect(Path(temp) / "public" / "gateway.sqlite")
            ) as c:
                digest = generate_password_hash(password)
                c.executemany(
                    "INSERT INTO users VALUES(?,?,?)",
                    [(u, "student", digest) for u in members],
                )
                c.commit()
            clients = [requests.Session() for _ in members]
            for http, u in zip(clients, members):
                http.post(
                    url + "/api/login", json=dict(user=u, password=password), timeout=5
                ).raise_for_status()
            with closing(
                sqlite3.connect(Path(temp) / "public" / "catalog.sqlite")
            ) as c:
                for u in members:
                    c.executemany(
                        "INSERT INTO members VALUES(?,?)",
                        [(u, k) for k in ("cc", "os", "db")],
                    )
                ids = []
                for i in range(20):
                    key = library.insert(c, "cc", "样本 %d" % i, "课件", state="live")
                    ids.append(key)
                    library.index(
                        c,
                        key,
                        [
                            (
                                f"第 {n + 1} 页",
                                f"案例 {i}-{n}：任务处理器调度与资源分配。云端数据库事务提交异常时需要检查日志恢复策略。容器编排涉及资源调度。",
                            )
                            for n in range(25)
                        ],
                    )
                c.commit()
                for label in ["single", "cross"]:
                    if label == "cross":
                        c.executemany(
                            "UPDATE docs SET course=? WHERE id=?",
                            [
                                (("cc", "os", "db")[i % 3], key)
                                for i, key in enumerate(ids)
                            ],
                        )
                        c.commit()

                    def query(i):
                        t = time.perf_counter()
                        try:
                            res = clients[i].post(
                                url + "/api/catalog/search",
                                json=dict(
                                    course="cc", q="容器资源调度与数据库事务恢复"
                                ),
                                timeout=5,
                            )
                            cost = time.perf_counter() - t
                            refs = res.json()["refs"]
                            ok = {r["course"] for r in refs} == (
                                {"cc"} if label == "single" else {"cc", "os", "db"}
                            ) and all(
                                r["loc"] and r["ver"] == 1 and r["text"] for r in refs
                            )
                            return cost, ok
                        except Exception:
                            return time.perf_counter() - t, False

                    cold = query(0)
                    with ThreadPoolExecutor(10) as pool:
                        times = sorted(
                            v
                            for batch in pool.map(
                                lambda i: [query(i) for j in range(10)], range(10)
                            )
                            for v in batch
                        )
                    failures = sum(not ok for _, ok in times)
                    print(
                        label,
                        "n=100 users=10 cold=%.3f median=%.3f p95=%.3f failed=%d"
                        % (
                            cold[0],
                            median(x[0] for x in times),
                            times[94][0],
                            failures,
                        ),
                        flush=True,
                    )
                    assert cold[1] and failures <= 1 and times[94][0] <= 3


if __name__ == "__main__":
    measure()
