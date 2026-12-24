"""Create local demo settings on demand. Never print passwords or replace an existing file."""

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USERS = ("student", "peer", "admin")
PASSWORD_KEYS = tuple("ATLAS_" + user.upper() + "_PASSWORD" for user in USERS)


def initialize(path):
    with open(
        path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)
    ) as out:
        for key in ("ATLAS_SECRET", *PASSWORD_KEYS):
            out.write(
                f"{key}={secrets.token_urlsafe(32 if key == 'ATLAS_SECRET' else 15)}\n"
            )


def credentials():
    path = ROOT / ".env"
    if not path.exists() and not all(os.getenv(k) for k in PASSWORD_KEYS):
        initialize(path)
        print("已生成本机演示密码，请在项目根目录的 .env 中查看。")
    settings = {}
    if path.exists():
        for line in path.read_text("utf-8-sig").splitlines():
            k, _, v = line.strip().partition("=")
            if k in PASSWORD_KEYS:
                settings[k] = v
    return {k: os.getenv(k, settings.get(k, "")) for k in PASSWORD_KEYS}


if __name__ == "__main__":
    path = ROOT / ".env"
    if not path.exists():
        initialize(path)
        print("已生成 .env。")
    else:
        print("已保留现有 .env。")
