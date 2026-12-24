"""Offline backups. Always copy to a new directory, never replace an active database."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from services.common import DATA


def copy(source, destination):
    files = ["catalog", "gateway", "qa", "study"]
    if not all((source / (name + ".sqlite")).is_file() for name in files):
        raise FileNotFoundError("需要完整的四个数据库。")
    destination.mkdir(parents=True, exist_ok=False)
    for name in files:
        src = source / (name + ".sqlite")
        with (
            closing(
                sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)
            ) as a,
            closing(sqlite3.connect(destination / src.name)) as b,
        ):
            a.backup(b)
            if name == "gateway":
                b.execute("DELETE FROM sessions")
                b.commit()
            if b.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("数据库完整性检查失败")


if __name__ == "__main__":
    p = argparse.ArgumentParser(
        description="请先关闭服务。备份与还原均写入全新目录，登录会话自动清空。"
    )
    p.add_argument("destination", type=Path)
    p.add_argument("--source", type=Path, default=DATA / "public")
    args = p.parse_args()
    copy(args.source, args.destination)
    print("四库复制及完整性检查通过。")
