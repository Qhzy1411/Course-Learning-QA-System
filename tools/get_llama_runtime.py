"""Install the pinned official Windows CPU package; never install Python bindings."""

import hashlib
from pathlib import Path, PurePosixPath
import shutil
import sys
import sysconfig
import tempfile
import zipfile

import requests

from services.llama_runtime import RUNTIME, VERSION, Server, model_path

URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{VERSION}/llama-{VERSION}-bin-win-cpu-x64.zip"
SHA256 = "3b6294cce190079e62d8d331557991d0ce88108451f1d34b4b187679eb6e1f4a"


def prepare():
    if sysconfig.get_platform() != "win-amd64":
        raise RuntimeError(
            "自动安装仅支持标准 Windows x64；其他平台请构建同版本 llama-server 并设置 ATLAS_LLAMA_SERVER。"
        )
    manifest = RUNTIME / "verified-files.txt"
    if manifest.is_file():
        try:
            entries = [
                line.split(" ", 1)
                for line in manifest.read_text(encoding="utf-8").splitlines()
            ]
            if (
                entries
                and (RUNTIME / "llama-server.exe").is_file()
                and all(
                    hashlib.sha256((RUNTIME / name).read_bytes()).hexdigest() == digest
                    for digest, name in entries
                )
            ):
                return RUNTIME / "llama-server.exe"
        except (OSError, ValueError):
            pass
        raise RuntimeError(
            "已有 llama.cpp 运行包校验失败，请将 local/llama 中对应版本目录重命名后重试。"
        )
    RUNTIME.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME.parent) as temporary:
        stage = Path(temporary)
        archive = stage / "runtime.zip"
        sha = hashlib.sha256()
        with requests.get(URL, stream=True, timeout=(15, 90)) as response:
            response.raise_for_status()
            with archive.open("wb") as target:
                for chunk in response.iter_content(1024**2):
                    target.write(chunk)
                    sha.update(chunk)
        if sha.hexdigest() != SHA256:
            raise ValueError("llama.cpp 运行包 SHA-256 校验失败，未安装。")
        extracted = stage / "files"
        with zipfile.ZipFile(archive) as package:
            for item in package.infolist():
                path = PurePosixPath(item.filename.replace("\\", "/"))
                if path.is_absolute() or ".." in path.parts or ":" in item.filename:
                    raise ValueError("运行包包含非法路径")
            package.extractall(extracted)
        if not (extracted / "llama-server.exe").is_file():
            raise ValueError("运行包缺少 llama-server.exe")
        entries = [
            f"{hashlib.sha256(p.read_bytes()).hexdigest()} {p.relative_to(extracted).as_posix()}"
            for p in sorted(extracted.rglob("*"))
            if p.is_file()
        ]
        (extracted / manifest.name).write_text(
            "\n".join(entries) + "\n", encoding="utf-8"
        )
        if RUNTIME.exists():
            raise RuntimeError("运行目录已存在但不完整，请将其重命名后重试。")
        shutil.move(str(extracted), RUNTIME)
    print(f"llama.cpp {VERSION} CPU 运行包校验通过", flush=True)
    return RUNTIME / "llama-server.exe"


if __name__ == "__main__":
    try:
        prepare()
        if "--check" in sys.argv:
            path = model_path()
            if path is None:
                raise RuntimeError(
                    "未找到可用模型，请先运行 python -m tools.get_learning_models，并检查 ATLAS_NO_MODEL。"
                )
            with Server(path):
                print("本机 CPU 模型加载检查通过", flush=True)
    except (
        OSError,
        ValueError,
        RuntimeError,
        requests.RequestException,
        zipfile.BadZipFile,
    ) as error:
        sys.exit(str(error))
