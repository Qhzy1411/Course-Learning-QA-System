"""Remember a verified course key for this Windows user and installation."""

from pathlib import Path
import re
import tempfile

FILE = Path(__file__).resolve().parents[1] / "local" / "course-key.dpapi"
UI_FORBIDDEN = 1  # CRYPTPROTECT_UI_FORBIDDEN; no machine-wide key sharing.


def load():
    if not FILE.is_file():
        return ""
    import win32crypt
    import pywintypes

    try:
        _, plain = win32crypt.CryptUnprotectData(
            FILE.read_bytes(), None, None, None, UI_FORBIDDEN
        )
        if re.fullmatch(rb"[0-9a-f]{64}", plain):
            return plain.decode("ascii")
    except (OSError, pywintypes.error):
        pass
    print("当前 Windows 用户无法读取已保存的课程密钥，请重新输入。")
    return ""


def remember(key):
    import win32crypt
    import pywintypes

    try:
        encrypted = win32crypt.CryptProtectData(
            key.encode("ascii"), "Zhixing course key", None, None, None, UI_FORBIDDEN
        )
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=FILE.parent, delete=False) as f:
            temporary = Path(f.name)
            f.write(encrypted)
        try:
            temporary.replace(FILE)
        finally:
            temporary.unlink(missing_ok=True)
    except (OSError, pywintypes.error):
        print("已解锁本次演示，但无法保存课程密钥，下次启动需重新输入。")
        return
    print("课程密钥已由 Windows 加密保存，下次启动可自动解锁。")


def forget():
    FILE.unlink(missing_ok=True)
    print("已清除本机保存的课程密钥。下次启动可输入新密钥或直接回车。")
