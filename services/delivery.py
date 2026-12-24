"""Persist cleanup in the same transaction as the business decision."""

from threading import Event, Thread

from flask import g

from .common import Problem, call, db, now, schema


def setup(name):
    schema(
        name,
        """CREATE TABLE IF NOT EXISTS cleanup(target TEXT,object TEXT,actor TEXT,role TEXT,trace TEXT,attempts INT DEFAULT 0,due INT,PRIMARY KEY(target,object));""",
    )


def enqueue(c, target, key):
    c.execute(
        "INSERT OR IGNORE INTO cleanup VALUES(?,?,?,?,?,0,?)",
        (target, key, g.user, g.role, g.trace, now()),
    )


def dispatch(app):
    name = app.name
    with db(name) as c:
        jobs = c.execute(
            "SELECT * FROM cleanup WHERE due<=? ORDER BY due LIMIT 20", (now(),)
        ).fetchall()
    for job in jobs:
        with app.app_context():
            g.user, g.role, g.trace = job["actor"], job["role"], job["trace"]
            target, key = job["target"], job["object"]
            payload = {"doc" if name == "catalog" else "task": key}
            if name == "catalog" and key.startswith("course:"):
                payload = {"course": key.removeprefix("course:")}
            try:
                call(
                    target,
                    "/internal/purge",
                    payload,
                    timeout=2,
                )
            except Problem:
                app.logger.warning("retry cleanup trace=%s target=%s", g.trace, target)
                with db(name, True) as c:
                    c.execute(
                        "UPDATE cleanup SET attempts=attempts+1,due=? WHERE target=? AND object=?",
                        (now() + min(60, 2 ** min(6, job["attempts"])), target, key),
                    )
            else:
                with db(name, True) as c:
                    c.execute(
                        "DELETE FROM cleanup WHERE target=? AND object=?", (target, key)
                    )


def start(app):
    def worker():
        while True:
            try:
                dispatch(app)
            except Exception as e:
                app.logger.error("cleanup failure %s", type(e).__name__)
            Event().wait(1)

    Thread(target=worker, daemon=True).start()
