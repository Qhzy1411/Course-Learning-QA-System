"""Manage a CPU-only llama.cpp process and its authenticated loopback client."""

import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import time
from urllib.parse import urlsplit

import requests

from .common import ROOT, Problem

VERSION = "b13729"
RUNTIME = ROOT / "local" / "llama" / VERSION / "win-cpu-x64"


def model_path():
    if os.getenv("ATLAS_NO_MODEL"):
        return None
    preferred = ROOT / "local/qwen35.gguf"
    path = Path(
        os.getenv(
            "ATLAS_MODEL",
            preferred if preferred.is_file() else ROOT / "local/model.gguf",
        )
    )
    return path.resolve() if path.is_file() else None


def architecture(path):
    """Read GGUF metadata without loading tensors or importing a native binding."""
    sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
    with path.open("rb") as source:

        def number(fmt):
            return struct.unpack(fmt, source.read(struct.calcsize(fmt)))[0]

        def string():
            size = number("<Q")
            if size > 4 * 1024**2:
                raise ValueError("GGUF metadata string is too large")
            return source.read(size).decode("utf-8")

        def skip(kind):
            if kind in sizes:
                source.seek(sizes[kind], 1)
            elif kind == 8:
                source.seek(number("<Q"), 1)
            elif kind == 9:
                item, count = number("<I"), number("<Q")
                if item in sizes:
                    source.seek(sizes[item] * count, 1)
                elif item == 8:
                    for _ in range(count):
                        skip(item)
                else:
                    raise ValueError("Unsupported GGUF array type")
            else:
                raise ValueError("Unsupported GGUF metadata type")

        if source.read(4) != b"GGUF" or number("<I") not in (2, 3):
            raise ValueError("Expected a GGUF v2/v3 model")
        number("<Q")  # Tensor count; tensors themselves are never read here.
        for _ in range(number("<Q")):
            key, kind = string(), number("<I")
            if key == "general.architecture" and kind == 8:
                return string()
            skip(kind)
    return ""


class Server:
    def __init__(self, path, *, timeout=90):
        self.path = path
        self.timeout = timeout
        self.process = None
        self.log = None
        self.key = secrets.token_urlsafe(32)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"

    @property
    def connection(self):
        return {"ATLAS_LLAMA_URL": self.url, "ATLAS_LLAMA_KEY": self.key}

    def __enter__(self):
        binary = Path(
            os.getenv("ATLAS_LLAMA_SERVER", RUNTIME / "llama-server.exe")
        ).resolve()
        if not binary.is_file():
            raise RuntimeError(
                "未找到 llama.cpp CPU 服务，请运行 python -m tools.get_llama_runtime --check；自备运行包可设置 ATLAS_LLAMA_SERVER。"
            )
        log_path = ROOT / "local" / f"llama-server-{self.port}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log = log_path.open("w", encoding="utf-8")
        # Ignore inherited llama.cpp options: model tools, networking and GPU
        # settings must not silently change this read-only CPU worker.
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("ATLAS_", "LLAMA_"))
        }
        env["LLAMA_API_KEY"] = self.key
        command = [
            str(binary),
            "-m",
            str(self.path),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "-c",
            "4096",
            "-t",
            os.getenv("ATLAS_THREADS", "6"),
            "-ngl",
            "0",
            "-np",
            "1",
            "--no-webui",
            "--no-slots",
        ]
        try:
            self.process = subprocess.Popen(
                command,
                env=env,
                stdout=self.log,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                start_new_session=os.name != "nt",
            )
            with requests.Session() as http:
                http.trust_env = False
                until = time.monotonic() + self.timeout
                while time.monotonic() < until:
                    if self.process.poll() is not None:
                        raise RuntimeError(
                            f"llama.cpp 启动失败（退出码 {self.process.returncode}），请查看 {log_path}"
                        )
                    try:
                        response = http.get(
                            self.url + "/props",
                            headers={"Authorization": "Bearer " + self.key},
                            timeout=0.5,
                        )
                        if response.ok and response.json().get("model_path") == str(
                            self.path
                        ):
                            return self
                    except (requests.RequestException, ValueError):
                        pass
                    time.sleep(0.1)
            raise RuntimeError(f"llama.cpp 加载模型超时，请查看 {log_path}")
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if self.log is not None:
            self.log.close()


class Client:
    def __init__(self, path):
        self.url = os.environ["ATLAS_LLAMA_URL"]
        parsed = urlsplit(self.url)
        if (
            parsed.scheme != "http"
            or parsed.hostname != "127.0.0.1"
            or not parsed.port
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError("推理地址必须是本机回环 HTTP 服务")
        self.http = requests.Session()
        self.http.trust_env = False
        self.http.headers["Authorization"] = "Bearer " + os.environ["ATLAS_LLAMA_KEY"]
        self.metadata = {"general.architecture": architecture(path)}

    def post(self, path, payload):
        try:
            response = self.http.post(
                self.url + path, json=payload, timeout=(0.7, 30), allow_redirects=False
            )
            if response.status_code == 429 or response.status_code == 503:
                raise Problem(503, "本地推理服务暂不可用")
            response.raise_for_status()
            if not response.ok or response.is_redirect:
                raise ValueError("Unexpected inference response")
            return response.json()
        except requests.ConnectTimeout:
            raise Problem(503, "本地推理服务无法连接") from None
        except requests.Timeout:
            raise Problem(504, "本地推理等待超时") from None
        except (requests.RequestException, ValueError):
            raise Problem(503, "本地推理服务暂不可用") from None

    def create_completion(self, prompt, *, max_tokens, repeat_penalty, **options):
        result = self.post(
            "/completion",
            {
                "prompt": prompt,
                "n_predict": max_tokens,
                "repeat_penalty": repeat_penalty,
                "seed": 17,
                "top_k": 40,
                "top_p": 0.95,
                "min_p": 0.05,
                "cache_prompt": False,
                **options,
            },
        )
        return {
            "choices": [
                {
                    "text": result["content"],
                    "finish_reason": "length"
                    if result.get("stop_type") == "limit" or result.get("truncated")
                    else "stop",
                }
            ]
        }

    def create_chat_completion(self, **options):
        return self.post("/v1/chat/completions", {"seed": 17, **options})
