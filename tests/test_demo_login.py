"""Verify the demo launcher without reading real credentials or course packs."""

import secrets

import pytest
import requests

import start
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
    monkeypatch.setenv("ATLAS_DEMO_LOGIN", "1")
    with start.cluster() as (url, _):
        assert requests.get(url + "/health", timeout=5).json()["demoLogin"] is False
        for password, status in (("123456", 401), (custom, 200)):
            form = {"user": "admin", "password": password}
            response = requests.post(url + "/api/login", json=form, timeout=5)
            assert response.status_code == status
