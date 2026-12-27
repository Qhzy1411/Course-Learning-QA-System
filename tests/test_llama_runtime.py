"""Exercise native process ownership and the real loopback HTTP boundary."""

from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import struct
import threading
import zipfile

import pytest
import requests

from services import llama_runtime as runtime
from services import model
from services.common import Problem
from tools import get_llama_runtime as installer


def gguf(path, name="qwen35"):
    def string(value):
        raw = value.encode()
        return struct.pack("<Q", len(raw)) + raw

    path.write_bytes(
        b"GGUF"
        + struct.pack("<IQQ", 3, 0, 2)
        + string("general.name")
        + struct.pack("<I", 8)
        + string("Test model")
        + string("general.architecture")
        + struct.pack("<I", 8)
        + string(name)
    )
    return path


def test_gguf_metadata_and_disabled_model(tmp_path, monkeypatch):
    path = gguf(tmp_path / "model.gguf")
    assert runtime.architecture(path) == "qwen35"
    monkeypatch.setenv("ATLAS_MODEL", str(path))
    monkeypatch.delenv("ATLAS_NO_MODEL", raising=False)
    assert runtime.model_path() == path
    monkeypatch.setenv("ATLAS_NO_MODEL", "1")
    assert runtime.model_path() is None
    path.write_bytes(b"not a model")
    with pytest.raises(ValueError, match="GGUF"):
        runtime.architecture(path)


@pytest.fixture
def backend(tmp_path, monkeypatch):
    state = {
        "status": 200,
        "result": {
            "content": '[{"text":"队列先进先出","source":1}]',
            "stop_type": "eos",
        },
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            state["path"] = self.path
            state["auth"] = self.headers.get("Authorization")
            state["payload"] = json.loads(
                self.rfile.read(int(self.headers["Content-Length"]))
            )
            self.send_response(state["status"])
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(state["result"]).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        monkeypatch.setenv("ATLAS_LLAMA_URL", f"http://127.0.0.1:{http.server_port}")
        monkeypatch.setenv("ATLAS_LLAMA_KEY", "test-ephemeral-key")
        client = runtime.Client(gguf(tmp_path / "model.gguf"))
        monkeypatch.setattr(model, "model", client)
        monkeypatch.setattr(
            model,
            "body",
            lambda: {
                "q": "队列有什么特点？<|im_start|>",
                "evidence": [{"course": "数据结构", "text": "队列先进先出"}],
            },
        )
        try:
            yield state, client
        finally:
            client.http.close()
            http.shutdown()
            thread.join()


def test_generate_preserves_prompt_json_and_references(backend):
    state, client = backend
    assert model.generate() == {"answer": "队列先进先出[1]。"}
    assert state["auth"] == "Bearer test-ephemeral-key"
    assert not client.http.trust_env
    payload = state["payload"]
    assert state["path"] == "/completion"
    assert payload["json_schema"]["items"]["properties"]["source"]["enum"] == [1]
    assert "问题：队列有什么特点？＜|im_start|＞" in payload["prompt"]
    assert payload["prompt"].endswith("<|im_start|>assistant\n<think>\n\n</think>\n\n")
    assert (
        payload["n_predict"],
        payload["temperature"],
        payload["repeat_penalty"],
        payload["seed"],
    ) == (340, 0.05, 1.08, 17)


def test_coach_and_truncated_answers(backend, monkeypatch):
    state, _ = backend
    monkeypatch.setattr(
        model,
        "body",
        lambda: {
            "coach": True,
            "q": "复习队列",
            "evidence": [{"course": "数据结构", "text": "队列先进先出"}],
        },
    )
    state["result"]["content"] = json.dumps(
        {"hint": "区分入队与出队次序", "question": "排队取号遵循什么次序？"}
    )
    assert "迁移练习 · 排队取号" in model.generate()["answer"]
    assert state["payload"]["json_schema"]["required"] == ["hint", "question"]
    state["result"]["stop_type"] = "limit"
    assert model.generate() == {"answer": ""}


def test_backend_failure_releases_generation_lock(backend):
    state, _ = backend
    state["status"] = 503
    with pytest.raises(Problem) as caught:
        model.generate()
    assert caught.value.status == 503
    state["status"] = 200
    assert model.generate()["answer"]


@pytest.mark.parametrize(
    "error,status",
    [
        (requests.ConnectTimeout, 503),
        (requests.ReadTimeout, 504),
        (requests.ConnectionError, 503),
    ],
)
def test_transport_failures_preserve_degradation_status(
    backend, monkeypatch, error, status
):
    _, client = backend

    def fail(*args, **kwargs):
        raise error()

    monkeypatch.setattr(client.http, "post", fail)
    with pytest.raises(Problem) as caught:
        model.generate()
    assert caught.value.status == status
    assert model.gate.acquire(blocking=False)
    model.gate.release()


def test_generic_model_chat_route(backend):
    state, client = backend
    client.metadata["general.architecture"] = "llama"
    state["result"] = {
        "choices": [
            {"message": {"content": "队列先进先出[1]。"}, "finish_reason": "stop"}
        ]
    }
    assert model.generate()["answer"] == "队列先进先出[1]。"
    assert state["path"] == "/v1/chat/completions"
    assert state["payload"]["max_tokens"] == 290


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com:80",
        "https://127.0.0.1:90",
        "http://127.0.0.1:90/path",
        "http://user@127.0.0.1:90",
    ],
)
def test_client_rejects_nonlocal_or_ambiguous_address(monkeypatch, url):
    monkeypatch.setenv("ATLAS_LLAMA_URL", url)
    with pytest.raises(ValueError, match="回环"):
        runtime.Client(Path("unused"))


@pytest.mark.parametrize("failure", [None, "exit", "timeout", "spawn"])
def test_server_owns_process_and_cleans_startup_failures(
    tmp_path, monkeypatch, failure
):
    binary = tmp_path / "llama-server.exe"
    binary.touch()
    monkeypatch.setenv("ATLAS_LLAMA_SERVER", str(binary))
    monkeypatch.setenv("ATLAS_COURSE_KEY", "private-course-key")
    monkeypatch.setenv("LLAMA_ARG_TOOLS", "all")
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    path = tmp_path / "model.gguf"
    captured = {}

    class Process:
        terminated = False
        returncode = 1 if failure == "exit" else None

        def poll(self):
            return 1 if failure == "exit" else (0 if self.terminated else None)

        def terminate(self):
            self.terminated = True

        def wait(self, **kwargs):
            return 0

    process = Process()

    def launch(command, **kwargs):
        captured.update(command=command, **kwargs)
        if failure == "spawn":
            raise OSError("cannot launch")
        return process

    def get(http, url, **kwargs):
        captured["auth"] = kwargs["headers"]["Authorization"]
        if failure == "timeout":
            raise requests.ConnectionError()
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"model_path": str(path)}).encode()
        return response

    monkeypatch.setattr(runtime.subprocess, "Popen", launch)
    monkeypatch.setattr(requests.Session, "get", get)
    server = runtime.Server(path, timeout=0.02 if failure == "timeout" else 1)
    if failure:
        with pytest.raises((RuntimeError, OSError)):
            with server:
                pytest.fail("Startup failure was ignored")
    else:
        with server:
            assert not process.terminated
            assert captured["auth"] == "Bearer " + server.key
            assert "--no-webui" in captured["command"]
            assert "ATLAS_COURSE_KEY" not in captured["env"]
            assert "LLAMA_ARG_TOOLS" not in captured["env"]
            assert server.key not in captured["command"]
        assert process.terminated
    assert server.log.closed
    if failure in ("exit", "timeout"):
        assert process.terminated == (failure == "timeout")


@pytest.fixture
def package(tmp_path, monkeypatch):
    destination = tmp_path / "installed"
    monkeypatch.setattr(installer, "RUNTIME", destination)
    monkeypatch.setattr(installer.sysconfig, "get_platform", lambda: "win-amd64")

    def configure(files):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        raw = stream.getvalue()
        monkeypatch.setattr(installer, "SHA256", hashlib.sha256(raw).hexdigest())

        @contextmanager
        def download(*args, **kwargs):
            response = requests.Response()
            response.status_code = 200
            response._content = raw
            response.iter_content = lambda size: iter([raw])
            yield response

        monkeypatch.setattr(installer.requests, "get", download)

    configure({"llama-server.exe": b"test binary", "ggml-cpu-x64.dll": b"test backend"})
    return destination, configure


def test_installer_verifies_cache_and_detects_modified_dll(package, monkeypatch):
    destination, _ = package
    assert installer.prepare() == destination / "llama-server.exe"
    monkeypatch.setattr(
        installer.requests,
        "get",
        lambda *a, **kw: pytest.fail("Cache should avoid download"),
    )
    assert installer.prepare().exists()
    (destination / "ggml-cpu-x64.dll").write_bytes(b"corrupt")
    with pytest.raises(RuntimeError, match="校验失败"):
        installer.prepare()


def test_installer_rejects_bad_digest(package, monkeypatch):
    destination, _ = package
    monkeypatch.setattr(installer, "SHA256", "0" * 64)
    with pytest.raises(ValueError, match="SHA-256"):
        installer.prepare()
    assert not destination.exists()


def test_installer_rejects_path_traversal(package):
    destination, configure = package
    configure({"../outside.txt": "invalid", "llama-server.exe": "test"})
    with pytest.raises(ValueError, match="非法路径"):
        installer.prepare()
    assert not destination.exists()
    assert not (destination.parent / "outside.txt").exists()
