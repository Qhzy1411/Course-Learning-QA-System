"""Preflight checks for setup.cmd; uses only the Python standard library."""

import importlib.util
from pathlib import Path
import sys
import sysconfig


def problem(require_venv=False):
    """Return an actionable error, or an empty string for a supported runtime."""
    platform = sysconfig.get_platform()
    if (
        sys.implementation.name != "cpython"
        or sys.version_info[:2] not in ((3, 12), (3, 13))
        or platform != "win-amd64"
    ):
        return (
            "Requires standard Windows CPython 3.12 or 3.13 x64; found "
            f"{sys.version.split()[0]} ({platform}) at {sys.executable}."
        )
    if require_venv:
        expected = Path(__file__).resolve().parents[1] / ".venv"
        if sys.prefix == sys.base_prefix or Path(sys.prefix).resolve() != expected:
            return "Python is not running in this project's .venv."
        if importlib.util.find_spec("pip") is None:
            return "The existing .venv has no pip and must be recreated."
    return ""


if __name__ == "__main__":
    error = problem(require_venv="--venv" in sys.argv[1:])
    if error:
        print(error, file=sys.stderr)
        sys.exit(1)
