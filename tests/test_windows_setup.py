"""Validate runtime selection and exercise CMD failures without installing assets."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import venv

import pytest

from tools import windows_python


@pytest.fixture
def supported_runtime(monkeypatch):
    monkeypatch.setattr(sys.implementation, "name", "cpython")
    monkeypatch.setattr(sys, "version_info", (3, 12, 11))
    monkeypatch.setattr(windows_python.sysconfig, "get_platform", lambda: "win-amd64")


@pytest.mark.parametrize("version", [(3, 12, 11), (3, 13, 5)])
def test_supported_runtime(supported_runtime, monkeypatch, version):
    monkeypatch.setattr(sys, "version_info", version)
    assert windows_python.problem() == ""


@pytest.mark.parametrize(
    "version, platform, implementation",
    [
        ((3, 12, 11), "mingw_x86_64_msvcrt_gnu", "cpython"),
        ((3, 14, 0), "win-amd64", "cpython"),
        ((3, 11, 0), "win-amd64", "cpython"),
        ((3, 12, 0), "win32", "cpython"),
        ((3, 12, 0), "win-arm64", "cpython"),
        ((3, 12, 0), "win-amd64", "pypy"),
    ],
)
def test_unsupported_runtime(monkeypatch, version, platform, implementation):
    monkeypatch.setattr(sys, "version_info", version)
    monkeypatch.setattr(sys.implementation, "name", implementation)
    monkeypatch.setattr(windows_python.sysconfig, "get_platform", lambda: platform)
    assert (
        "Requires standard Windows CPython 3.12 or 3.13 x64" in windows_python.problem()
    )


@pytest.mark.parametrize("location", ["base", "other", "project"])
def test_venv_location(supported_runtime, monkeypatch, tmp_path, location):
    expected = Path(windows_python.__file__).resolve().parents[1] / ".venv"
    prefix = {"base": sys.base_prefix, "other": str(tmp_path), "project": str(expected)}
    monkeypatch.setattr(sys, "prefix", prefix[location])
    monkeypatch.setattr(
        windows_python.importlib.util, "find_spec", lambda name: object()
    )
    error = windows_python.problem(require_venv=True)
    assert error == (
        ""
        if location == "project"
        else "Python is not running in this project's .venv."
    )


def test_venv_without_pip(supported_runtime, monkeypatch):
    expected = Path(windows_python.__file__).resolve().parents[1] / ".venv"
    monkeypatch.setattr(sys, "prefix", str(expected))
    monkeypatch.setattr(windows_python.importlib.util, "find_spec", lambda name: None)
    assert "has no pip" in windows_python.problem(require_venv=True)


@pytest.fixture
def cmd_project(tmp_path):
    root = Path(__file__).resolve().parents[1]
    project = tmp_path / "project with spaces"
    project.mkdir()
    shutil.copy2(root / "setup.cmd", project / "setup.cmd")
    (project / "tools").mkdir()
    shutil.copy2(
        root / "tools" / "windows_python.py", project / "tools" / "windows_python.py"
    )
    return project


def run_setup(project, python_dir=None):
    search = [str(Path(os.environ["SystemRoot"]) / "System32")]
    if python_dir:
        search.insert(0, str(python_dir))
    return subprocess.run(
        [os.environ["ComSpec"], "/d", "/c", str(project / "setup.cmd")],
        cwd=project.parent,
        env=dict(os.environ, PATH=os.pathsep.join(search)),
        input="\n",
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.skipif(os.name != "nt", reason="Windows CMD integration")
@pytest.mark.parametrize("environment", ["missing", "partial", "msys2"])
def test_cmd_reports_preflight_failure(cmd_project, environment):
    project = cmd_project
    if environment != "missing":
        (project / ".venv").mkdir()
        sentinel = project / ".venv" / "keep.txt"
        sentinel.write_text("preserve existing environment", encoding="utf-8")
    if environment == "msys2":
        (project / ".venv" / "bin").mkdir()
        (project / ".venv" / "bin" / "python.exe").touch()
    result = run_setup(project)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "Setup failed." in result.stdout
    assert "[2/4]" not in result.stdout
    assert "Ready." not in result.stdout
    if environment == "missing":
        assert "No compatible Python found." in result.stdout
        assert not (project / ".venv").exists()
    else:
        assert "The existing .venv is incomplete or incompatible" in result.stdout
        assert sentinel.read_text(encoding="utf-8") == "preserve existing environment"
    if environment == "msys2":
        assert "MSYS2/MinGW environments use a different layout" in result.stdout


@pytest.mark.skipif(
    sysconfig.get_platform() != "win-amd64", reason="Native Windows venv"
)
def test_cmd_rejects_existing_venv_without_pip(cmd_project):
    venv.EnvBuilder(with_pip=False).create(cmd_project / ".venv")
    result = run_setup(cmd_project)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "The existing .venv is incomplete or incompatible" in result.stdout
    assert "[2/4]" not in result.stdout


@pytest.mark.skipif(
    sysconfig.get_platform() != "win-amd64", reason="Native Windows venv"
)
@pytest.mark.parametrize(
    "scenario", ["create", "reuse", "pip_failure", "model_failure", "runtime_failure"]
)
def test_cmd_installation_stages(cmd_project, scenario):
    # Runtime compatibility is tested above. Stub that check and the two external
    # installation stages, while exercising real CMD branching and venv creation.
    project = cmd_project
    (project / "tools" / "windows_python.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "if '--venv' in sys.argv: Path('venv-checked').touch()\n",
        encoding="utf-8",
    )
    (project / "pip.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "Path('pip-called').write_text(' '.join(sys.argv[1:]))\n"
        f"sys.exit({1 if scenario == 'pip_failure' else 0})\n",
        encoding="utf-8",
    )
    (project / "tools" / "__init__.py").touch()
    (project / "tools" / "get_learning_models.py").write_text(
        "import sys\nfrom pathlib import Path\nPath('models-called').touch()\n"
        f"sys.exit({1 if scenario == 'model_failure' else 0})\n",
        encoding="utf-8",
    )
    (project / "tools" / "get_llama_runtime.py").write_text(
        "import sys\nfrom pathlib import Path\nPath('runtime-called').write_text(' '.join(sys.argv[1:]))\n"
        f"sys.exit({1 if scenario == 'runtime_failure' else 0})\n",
        encoding="utf-8",
    )
    if scenario != "create":
        venv.EnvBuilder(with_pip=False).create(project / ".venv")
    result = run_setup(project, python_dir=Path(sys._base_executable).parent)
    assert (project / ".venv" / "Scripts" / "python.exe").is_file()
    assert (project / "venv-checked").exists(), result.stdout + result.stderr
    assert (project / "pip-called").read_text() == (
        "install -r requirements.txt -r requirements-dev.txt"
    )
    assert (project / "models-called").exists() == (scenario != "pip_failure")
    assert (project / "runtime-called").exists() == (
        scenario not in ("pip_failure", "model_failure")
    )
    if (project / "runtime-called").exists():
        assert (project / "runtime-called").read_text() == "--check"
    if scenario in ("create", "reuse"):
        assert result.returncode == 0, result.stdout + result.stderr
        assert "Ready." in result.stdout
    else:
        assert result.returncode == 1, result.stdout + result.stderr
        assert "Setup failed." in result.stdout
        assert "Ready." not in result.stdout
