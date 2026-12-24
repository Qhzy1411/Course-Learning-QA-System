"""Download pinned, public local-inference assets only. No user data leaves this PC."""

import hashlib
import os
import tempfile
from pathlib import Path

import requests

ASSETS = {
    "bge/tokenizer.json": (
        "Xenova/bge-small-zh-v1.5",
        "tokenizer.json",
        "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
    ),
    "bge/model.onnx": (
        "Xenova/bge-small-zh-v1.5",
        "onnx/model_quantized.onnx",
        "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc",
    ),
    "qwen35.gguf": (
        "unsloth/Qwen3.5-2B-GGUF",
        "Qwen3.5-2B-Q4_K_M.gguf",
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223",
    ),
}


def download_parts(url, path, digest, size=1280835840):
    """Use explicit ranges when the host limits the size of individual transfers."""
    from concurrent.futures import ThreadPoolExecutor
    import time

    chunk = 4 * 1024**2

    def fetch(start):
        end = min(size, start + chunk) - 1
        dest = path.with_suffix(f".part{start}")
        if dest.exists() and dest.stat().st_size == end - start + 1:
            return dest
        for attempt in range(5):
            try:
                with requests.get(
                    url + f"?part={start}&try={attempt}",
                    headers={"Range": f"bytes={start}-{end}"},
                    stream=True,
                    timeout=(10, 26),
                ) as r:
                    if (
                        r.status_code == 206
                        and r.headers.get("Content-Range")
                        == f"bytes {start}-{end}/{size}"
                    ):
                        raw = r.content
                        if len(raw) == end - start + 1:
                            dest.write_bytes(raw)
                            return dest
            except requests.RequestException:
                pass
            time.sleep(attempt + 1)
        raise RuntimeError(f"模型分段 {start} 下载失败，可重试")

    sha = hashlib.sha256()
    with ThreadPoolExecutor(6) as pool:
        futures = [pool.submit(fetch, start) for start in range(0, size, chunk)]
        parts = [job.result() for job in futures]
    tmp = path.with_suffix(".assembling")
    with tmp.open("wb") as f:
        for part in parts:
            raw = part.read_bytes()
            sha.update(raw)
            f.write(raw)
    if sha.hexdigest() != digest:
        tmp.unlink()
        for part in parts:
            part.unlink()
        raise RuntimeError("模型校验失败")
    os.replace(tmp, path)
    for part in parts:
        part.unlink()


def prepare():
    for filename, (repo, remote, digest) in ASSETS.items():
        path = Path(__file__).resolve().parents[1] / "local" / filename
        path.parent.mkdir(exist_ok=True, parents=True)
        if path.exists():
            with path.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise ValueError(f"{filename} 校验失败，请检查已有文件。")
            continue
        for url in (
            f"https://modelscope.cn/models/{repo}/resolve/master/{remote}",
            f"https://huggingface.co/{repo}/resolve/main/{remote}",
        ):
            if filename == "qwen35.gguf" and "modelscope.cn" in url:
                try:
                    download_parts(url, path, digest)
                    print(filename, "分段下载校验通过", flush=True)
                    break
                except RuntimeError as err:
                    print(err, flush=True)
                    continue
            tmp = None
            try:
                with requests.get(url, stream=True, timeout=(15, 90)) as r:
                    r.raise_for_status()
                    with tempfile.NamedTemporaryFile(
                        dir=path.parent, delete=False
                    ) as f:
                        tmp = Path(f.name)
                        sha = hashlib.sha256()
                        for data in r.iter_content(1024**2):
                            f.write(data)
                            sha.update(data)
                if sha.hexdigest() != digest:
                    print(filename, "校验不符", tmp.stat().st_size, flush=True)
                    continue
                os.replace(tmp, path)
                print(filename, "校验通过", flush=True)
                break
            except requests.RequestException as e:
                print(filename, type(e).__name__, flush=True)
            finally:
                if tmp:
                    tmp.unlink(missing_ok=True)
        else:
            raise RuntimeError(f"{filename} 下载失败")


if __name__ == "__main__":
    prepare()
