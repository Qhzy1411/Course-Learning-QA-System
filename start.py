"""Local process supervisor. Each service runs in a separate process."""

import getpass
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import webbrowser
from contextlib import contextmanager

import requests

from services.common import BASE, NAMES, ROOT, digest
from tools import demo_key
from tools.init_env import PASSWORD_KEYS, credentials
from services.llama_runtime import Server, model_path


@contextmanager
def cluster(*, demo=False, interactive=False):
    if demo and os.getenv("ATLAS_BIND", "127.0.0.1") != "127.0.0.1":
        raise RuntimeError("演示登录仅限 127.0.0.1，请使用本机地址或移除 --demo。")
    os.chdir(ROOT)
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    env = dict(
        os.environ,
        ATLAS_SECRET=secrets.token_urlsafe(48),
        ATLAS_SHOWCASE=os.environ.get(
            "ATLAS_SHOWCASE", "0" if "ATLAS_DATA" in os.environ else "1"
        ),
        PYTHONIOENCODING="utf-8",
        PYTHONUNBUFFERED="1",
    )
    key = env.get("ATLAS_COURSE_KEY", "").strip().lower()
    save_key = False
    if interactive and not key:
        remember = demo and os.name == "nt"
        if remember:
            key = demo_key.load()
        if not key and sys.stdin.isatty():
            note = "，验证后为当前 Windows 用户加密保存" if remember else ""
            key = getpass.getpass(
                f"组内课程密钥（直接回车使用公开示例{note}）："
            ).strip().lower()
            save_key = bool(key) and remember
    env["ATLAS_COURSE_KEY"] = key
    env["ATLAS_DATA"] = str(
        Path(env.get("ATLAS_DATA", ROOT / "data")) / ("team" if key else "public")
    )
    env.pop("ATLAS_DEMO_LOGIN", None)
    passwords = {} if demo else credentials()
    if demo:
        print("本机演示登录已启用，三个演示账号的密码均为 123456。", flush=True)
    print("正在解锁组内资料，请稍候…" if key else "公开示例模式", flush=True)
    for name in PASSWORD_KEYS:
        env.pop(name, None)
    subprocess.run([sys.executable, "-m", "tools.seed"], check=True, env=env)
    env.pop("ATLAS_COURSE_KEY")
    env.pop("ATLAS_LOGIN_DIGEST", None)
    if save_key:
        demo_key.remember(key)
    if key and not demo:
        passwords["ATLAS_LOGIN_DIGEST"] = digest(key)
    executable = sys.executable
    if os.name == "nt" and sys.prefix != sys.base_prefix:
        # Windows venv redirectors can outlive their Popen handle. Start the actual
        # interpreter with the venv launcher path, so shutdown targets the worker.
        executable = sys._base_executable
        env["__PYVENV_LAUNCHER__"] = sys.executable
    children = []
    backend = None
    try:
        path = model_path()
        connection = {}
        if path:
            backend = Server(path)
            backend.__enter__()
            connection = backend.connection
        for name in [*NAMES[1:], NAMES[0]]:
            worker_env = dict(env)
            worker_env.pop("ATLAS_LLAMA_URL", None)
            worker_env.pop("ATLAS_LLAMA_KEY", None)
            if name == "model":
                worker_env.update(connection)
            if name == "gateway":
                worker_env.update(passwords)
                if demo:
                    worker_env["ATLAS_DEMO_LOGIN"] = "team" if key else "public"
            children.append(
                subprocess.Popen(
                    [executable, "-m", "services." + name],
                    env=worker_env,
                )
            )
        for _ in range(120):
            if any(p.poll() is not None for p in children):
                raise RuntimeError("启动失败，请检查端口和依赖。")
            try:
                if all(
                    requests.get(
                        f"http://127.0.0.1:{BASE + i}/health", timeout=0.4
                    ).json()["service"]
                    == name
                    for i, name in enumerate(NAMES)
                ):
                    break
            except requests.RequestException:
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("服务启动超时")
        url = f"http://127.0.0.1:{BASE}"
        if env["ATLAS_SHOWCASE"] == "1":
            for i in (2, 3):
                response = requests.post(
                    f"http://127.0.0.1:{BASE + i}/internal/examples",
                    headers={
                        "X-Service": env["ATLAS_SECRET"],
                        "X-Role": "admin",
                        "X-User": "admin",
                    },
                    json={},
                    timeout=12,
                )
                response.raise_for_status()
        print("课程知行已启动", url, "按 Ctrl+C 关闭", flush=True)
        yield url, children
    finally:
        for p in children:
            if p.poll() is None:
                p.terminate()
        for p in children:
            p.wait()
        if backend is not None:
            backend.__exit__(None, None, None)


if __name__ == "__main__":
    try:
        if "--forget-key" in sys.argv[1:]:
            demo_key.forget()
            sys.exit(0)
        with cluster(demo="--demo" in sys.argv[1:], interactive=True) as (url, children):
            if "--open" in sys.argv:
                webbrowser.open(url)
            degraded = False
            while children[-1].poll() is None:
                if not degraded and any(p.poll() is not None for p in children[:-1]):
                    print(
                        "部分服务已停止，网关继续提供可用功能。请重新启动以恢复全部服务。",
                        flush=True,
                    )
                    degraded = True
                time.sleep(1)
            raise RuntimeError("有服务退出，请查看上方错误并重新启动")
    except subprocess.CalledProcessError:
        sys.exit("资料初始化失败，服务未启动。")
    except KeyboardInterrupt:
        pass
