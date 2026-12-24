"""Fetch one pinned public weight. No application data is read."""

import hashlib
from pathlib import Path

import requests

url = "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf"
expected = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"


def prepare():
    path = Path(__file__).resolve().parents[1] / "local" / "model.gguf"
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("已有模型与预期不一致，保留原文件。")
        return
    tmp = path.with_suffix(".part")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        sha = hashlib.sha256()
        with tmp.open("wb") as f:
            for chunk in r.iter_content(2**20):
                sha.update(chunk)
                f.write(chunk)
        if sha.hexdigest() != expected:
            raise ValueError("模型校验失败")
        tmp.rename(path)


if __name__ == "__main__":
    prepare()
    print("模型校验通过")
