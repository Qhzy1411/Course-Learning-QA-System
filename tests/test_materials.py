import hashlib
import io
import secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import json
from zipfile import ZipFile
import pytest
from services import common, library
from tools.materials import install, import_archive


def test_materials_import(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "DATA", tmp_path)
    path = tmp_path / "manifest.json"
    buffer = io.BytesIO()
    example = dict(
        course="se",
        title="边界",
        kind="课件",
        chapter=10,
        ext="ppt",
        source="示例",
        pages=[
            dict(
                loc="幻灯片 1",
                body="边界值分析设计测试数据。",
                review=["如何选取边界值？", "验证端点。"],
                image="page.jpg",
            )
        ],
    )
    with ZipFile(buffer, "w") as z:
        z.writestr("materials.json", json.dumps(dict(version=1, docs=[example])))
        z.writestr("page.jpg", b"fixture")
    library.setup()
    with common.db("catalog", True) as c:
        library.initialize(c)
        own = library.insert(c, "se", "边界", "课件", owner="student", state="live")
    key = secrets.token_hex(32)
    cipher = AESGCM(bytes.fromhex(key))
    manifest = []
    for code in ["se", "db"]:
        name = f"sample-{code}.atlas.enc"
        nonce = secrets.token_bytes(12)
        raw = nonce + cipher.encrypt(nonce, buffer.getvalue(), name.encode())
        (tmp_path / name).write_bytes(raw)
        manifest.append(dict(name=name, sha256=hashlib.sha256(raw).hexdigest()))
    path.write_text(json.dumps(manifest))
    for wrong in ["", "invalid", secrets.token_hex(32)]:
        with pytest.raises(ValueError):
            install(path, wrong)
    (tmp_path / name).write_bytes(raw[:-1])
    with pytest.raises(ValueError):
        install(path, key)
    with common.db("catalog") as c:
        assert not library.valid(c, "peer")
    (tmp_path / name).write_bytes(raw)
    assert install(path, key) == 1
    assert install(path, key) == 0
    with pytest.raises(ValueError):
        install(path, secrets.token_hex(32))
    with common.db("catalog", True) as c:
        ref = library.search(c, "peer", "se", "边界值")["refs"][0]
        assert ref["id"] != own and ref["chapter"] == 10
        assert c.execute("SELECT count(*) FROM review_cards").fetchone()[0] == 1
        assert c.execute("SELECT count(*) FROM visuals").fetchone()[0] == 1
        library.remove(c, ref["id"])
    assert install(path, key) == 0
    with common.db("catalog") as c:
        assert library.valid(c, "student")[0]["id"] == own
        assert not library.valid(c, "peer")


def test_encrypted_supplement_skips_personal_retired_and_duplicate_pages(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(common, "DATA", tmp_path)
    library.setup()
    with common.db("catalog", True) as c:
        library.initialize(c)
        base = dict(course="se", kind="课件", ext="pdf", source="示例")
        docs = []
        for title, owner, state in [
            ("原版", "", "live"),
            ("私有", "student", "live"),
            ("停用", "", "stopped"),
            ("撤回", "", "withdrawn"),
        ]:
            library.insert(c, title=title, owner=owner, state=state, **base)
            docs.append(
                dict(
                    **base,
                    title=title,
                    supplement=True,
                    pages=[dict(loc="第 2 页", body="补页", image="2.jpg")],
                )
            )
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as z:
            z.writestr("materials.json", json.dumps(dict(version=1, docs=docs)))
            z.writestr("2.jpg", b"example")
        for _ in range(2):
            assert import_archive(c, buffer.getvalue()) == 0
        assert [
            tuple(r)
            for r in c.execute(
                "SELECT title,loc FROM docs d JOIN pages p ON p.doc=d.id "
                "JOIN visuals v ON v.page=p.id JOIN terms t ON t.rowid=p.id"
            )
        ] == [("原版", "第 2 页")]


def test_manifest_matches_current_encrypted_parts():
    root = common.ROOT / "imports"
    entries = json.loads((root / "manifest.json").read_bytes())
    assert {e["name"].split("-")[1][:2] for e in entries} == {
        code[:2] for group in library.GROUPS.values() for code in group.split()
    }
    for e in entries:
        with (root / e["name"]).open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == e["sha256"]
