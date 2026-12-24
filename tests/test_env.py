from tools import init_env


def test_fresh_demo_configuration(tmp_path, monkeypatch):
    monkeypatch.setattr(init_env, "ROOT", tmp_path)
    for key in init_env.PASSWORD_KEYS:
        monkeypatch.delenv(key, raising=False)
    settings = init_env.credentials()
    assert len(set(settings.values())) == 3
    assert all(12 <= len(p) <= 128 for p in settings.values())
    assert init_env.credentials() == settings
    monkeypatch.setenv(init_env.PASSWORD_KEYS[0], "local-test-override")
    assert init_env.credentials()[init_env.PASSWORD_KEYS[0]] == "local-test-override"
    assert "local-test-override" not in (tmp_path / ".env").read_text()
