import sqlite3
from contextlib import closing

import pytest

from tools.backup import copy


def test_round_trip(tmp_path):
    original = tmp_path / "a"
    original.mkdir()
    for name in ["gateway", "catalog", "qa", "study"]:
        with closing(sqlite3.connect(original / (name + ".sqlite"))) as c:
            c.executescript(
                "CREATE TABLE sessions(token);INSERT INTO sessions VALUES('x');CREATE TABLE demo(id);INSERT INTO demo VALUES(17);"
            )
    archive = tmp_path / "b"
    restored = tmp_path / "c"
    copy(original, archive)
    copy(archive, restored)
    with pytest.raises(FileExistsError):
        copy(archive, restored)
    for f in restored.glob("*.sqlite"):
        with closing(sqlite3.connect(f)) as c:
            assert c.execute("SELECT id FROM demo").fetchone() == (17,)
            if f.stem == "gateway":
                assert not c.execute("SELECT * FROM sessions").fetchall()
