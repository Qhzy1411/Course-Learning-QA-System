"""Authenticate every encrypted course before exposing a local workspace."""

import hashlib
import io
import json
import os
import re
from pathlib import Path
from zipfile import ZipFile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from services import library
from services.common import ROOT, db


def import_archive(c, plaintext):
    with ZipFile(io.BytesIO(plaintext)) as archive:
        content = json.loads(archive.read("materials.json"))
        if content["version"] != 1:
            raise ValueError("资料包格式不兼容")
        count = 0
        offered = {
            entry[:2] for group in library.GROUPS.values() for entry in group.split()
        }
        for d in content["docs"]:
            if d["course"] not in offered:
                continue
            if d["kind"] not in ("课件", "作业", "电子教材", "公开习题"):
                raise ValueError("资料包包含非共享类型")
            # A missing page can only be added to the original shared seed.
            if d.get("supplement"):
                parent = c.execute(
                    """SELECT id FROM docs WHERE course=? AND title=? AND kind='课件'
                    AND owner='' AND state='live' AND ver=1 AND source=? AND ext=?
                    AND raw IS NULL AND NOT EXISTS (
                        SELECT 1 FROM attempts WHERE attempts.doc=docs.id
                    )""",
                    (d["course"], d["title"], d["source"], d["ext"]),
                ).fetchone()
                if parent:
                    for page in d["pages"]:
                        if c.execute(
                            "SELECT 1 FROM pages WHERE doc=? AND loc=?",
                            (parent["id"], page["loc"]),
                        ).fetchone():
                            continue
                        pid = library.index_page(
                            c, parent["id"], page["loc"], page["body"]
                        )
                        c.execute(
                            "INSERT INTO visuals VALUES(?,?,?)",
                            (pid, d["ext"], archive.read(page["image"])),
                        )
                continue
            # Do not revive withdrawn versions, replace uploads or touch personal documents.
            if c.execute(
                "SELECT 1 FROM docs WHERE course=? AND title=? AND kind=? AND owner=''",
                (d["course"], d["title"], d["kind"]),
            ).fetchone():
                continue
            key = library.insert(
                c,
                d["course"],
                d["title"],
                d["kind"],
                ext=d["ext"],
                state="live",
                source=d["source"],
            )
            if d.get("chapter") is not None:
                c.execute(
                    "INSERT INTO lesson_order VALUES(?,?,?)",
                    (key, d["chapter"], d.get("part") or 0),
                )
            for p in d["pages"]:
                page = library.index_page(c, key, p["loc"], p["body"])
                if "image" in p:
                    c.execute(
                        "INSERT INTO visuals VALUES(?,?,?)",
                        (page, d["ext"], archive.read(p["image"])),
                    )
                if "solution" in p:
                    c.execute(
                        "INSERT INTO solutions VALUES(?,?,?,?)",
                        (page, *p["solution"]),
                    )
                if "review" in p:
                    c.execute(
                        "INSERT INTO review_cards VALUES(?,?,?)",
                        (page, *p["review"]),
                    )
            count += 1
        return count


def install(manifest: Path, secret: str):
    if not re.fullmatch(r"[a-fA-F0-9]{64}", secret):
        raise ValueError("课程密钥应为 64 个十六进制字符")
    cipher = AESGCM(bytes.fromhex(secret))
    entries = json.loads(manifest.read_bytes())
    if not entries or len({e["name"] for e in entries}) != len(entries):
        raise ValueError("课程清单为空或重复")
    library.setup()
    with db("catalog", True) as c:
        c.execute("CREATE TABLE IF NOT EXISTS imported_packs(digest TEXT PRIMARY KEY)")
        library.initialize(c)
        count = 0
        for entry in entries:
            name = entry["name"]
            if not re.fullmatch(r"sample-[a-z]{2}(?:-[0-9]{2})?\.atlas\.enc", name):
                raise ValueError("课程文件名无效")
            raw = (manifest.parent / name).read_bytes()
            expected = entry["sha256"]
            if len(raw) < 28 or hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError(f"课程文件校验失败，请重新获取 {name}")
            try:
                plain = cipher.decrypt(raw[:12], raw[12:], name.encode())
            except InvalidTag:
                raise ValueError("课程密钥错误或资料已损坏") from None
            if not c.execute(
                "SELECT 1 FROM imported_packs WHERE digest=?", (expected,)
            ).fetchone():
                count += import_archive(c, plain)
                c.execute("INSERT INTO imported_packs VALUES(?)", (expected,))
        return count


def optional_install():
    secret = os.environ.get("ATLAS_COURSE_KEY", "")
    if secret:
        try:
            count = install(ROOT / "imports" / "manifest.json", secret)
        except (OSError, ValueError) as exc:
            raise SystemExit(f"组内资料解锁失败。{exc}") from None
        print(f"组内资料校验通过，本次新增 {count} 份资料。", flush=True)
    else:
        print("当前使用公开示例库。", flush=True)
