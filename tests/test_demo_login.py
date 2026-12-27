"""Verify the demo launcher without reading real credentials or course packs."""

import secrets
import subprocess
import sys
from unittest.mock import Mock

import pytest
import requests

import start
from tools import demo_key
from tools.init_env import PASSWORD_KEYS


def test_demo_rejects_network_binding(monkeypatch):
    monkeypatch.setenv("ATLAS_BIND", "0.0.0.0")
    with pytest.raises(RuntimeError, match="127.0.0.1"):
        with start.cluster(demo=True):
            pytest.fail("demo must not start on a public interface")


def test_demo_login_and_return_to_normal(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "BASE", 19780)
    for name, value in {
        "ATLAS_PORT": "19780",
        "ATLAS_DATA": str(tmp_path),
        "ATLAS_BIND": "127.0.0.1",
        "ATLAS_COURSE_KEY": "",
        "ATLAS_NO_MODEL": "1",
        "ATLAS_SHOWCASE": "0",
    }.items():
        monkeypatch.setenv(name, value)
    custom = secrets.token_urlsafe(24)
    for key in PASSWORD_KEYS:
        monkeypatch.setenv(key, custom)
    with start.cluster(demo=True) as (url, _):
        assert requests.get(url + "/health", timeout=5).json()["demoLogin"] is True
        for account in ("student", "peer", "admin"):
            result = requests.post(
                url + "/api/login",
                json={"user": account, "password": "123456"},
                timeout=5,
            )
            assert result.status_code == 200
            assert result.json() == {
                "user": account,
                "role": "admin" if account == "admin" else "student",
            }
        bad = {"user": "admin", "password": "wrong"}
        assert requests.post(url + "/api/login", json=bad, timeout=5).status_code == 401

    # Reuse the same database. The regular launcher must restore configured passwords.
    monkeypatch.setenv("ATLAS_DEMO_LOGIN", "team")
    with start.cluster() as (url, _):
        assert requests.get(url + "/health", timeout=5).json()["demoLogin"] is False
        for password, status in (("123456", 401), (custom, 200)):
            form = {"user": "admin", "password": password}
            response = requests.post(url + "/api/login", json=form, timeout=5)
            assert response.status_code == status


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_course_key_round_trip(tmp_path, monkeypatch):
    file = tmp_path / "local" / "key.dpapi"
    monkeypatch.setattr(demo_key, "FILE", file)
    assert demo_key.load() == ""
    key = secrets.token_hex(32)
    demo_key.remember(key)
    assert key.encode() not in file.read_bytes()
    assert demo_key.load() == key
    file.write_bytes(b"invalid")
    assert demo_key.load() == ""
    demo_key.forget()
    assert not file.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows demo launcher")
def test_demo_remembers_only_verified_input(tmp_path, monkeypatch):
    monkeypatch.setattr(demo_key, "FILE", tmp_path / "demo.dpapi")
    monkeypatch.delenv("ATLAS_COURSE_KEY", raising=False)
    monkeypatch.setenv("ATLAS_BIND", "127.0.0.1")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    key = secrets.token_hex(32)
    prompt = Mock(return_value=key)
    monkeypatch.setattr(start.getpass, "getpass", prompt)
    seed = Mock(side_effect=subprocess.CalledProcessError(1, "seed"))
    monkeypatch.setattr(start.subprocess, "run", seed)
    with pytest.raises(subprocess.CalledProcessError):
        with start.cluster(demo=True, interactive=True):
            pytest.fail("unverified course pack must stop startup")
    assert not demo_key.FILE.exists()

    # Stop after a successful seed, before starting any services.
    seed.side_effect = None
    monkeypatch.setattr(start, "model_path", Mock(side_effect=StopAfterSeed))
    prompt.reset_mock()
    for _ in range(2):
        with pytest.raises(StopAfterSeed):
            with start.cluster(demo=True, interactive=True):
                pytest.fail("unexpected service startup")
        assert prompt.call_count == 1
        assert demo_key.load() == key

    monkeypatch.setenv("ATLAS_COURSE_KEY", secrets.token_hex(32))
    with pytest.raises(StopAfterSeed):
        with start.cluster(demo=True, interactive=True):
            pytest.fail("unexpected service startup")
    assert demo_key.load() == key
    assert prompt.call_count == 1


class StopAfterSeed(Exception):
    pass
