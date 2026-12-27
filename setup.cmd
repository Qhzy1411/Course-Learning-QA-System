@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
cd /d "%~dp0" || goto fail

echo [1/4] Checking Python and virtual environment...
if exist ".venv" goto check_venv

for %%V in (3.13 3.12) do (
 py -%%V -I "tools\windows_python.py" >nul 2>&1
 if not errorlevel 1 (
  set "SETUP_PYTHON_VERSION=%%V"
  goto create_with_launcher
 )
)
for /f "delims=" %%P in ('where.exe python 2^>nul') do (
 "%%P" -I "tools\windows_python.py" >nul 2>&1
 if not errorlevel 1 (
  set "SETUP_PYTHON=%%P"
  goto create_with_python
 )
)
goto missing_python

:create_with_launcher
py -%SETUP_PYTHON_VERSION% -I -m venv .venv || goto fail
goto check_venv

:create_with_python
"%SETUP_PYTHON%" -I -m venv .venv || goto fail

:check_venv
if not exist ".venv\Scripts\python.exe" goto invalid_venv
".venv\Scripts\python.exe" -I "tools\windows_python.py" --venv || goto invalid_venv

echo [2/4] Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt -r requirements-dev.txt || goto fail
echo [3/4] Downloading and verifying models...
".venv\Scripts\python.exe" -m tools.get_learning_models || goto fail
echo [4/4] Installing CPU runtime and checking model loading...
".venv\Scripts\python.exe" -m tools.get_llama_runtime --check || goto fail
echo Ready.
pause
exit /b 0

:missing_python
echo No compatible Python found. Install standard Windows CPython 3.12 or 3.13 x64.
echo MSYS2/MinGW Python and untested Python versions cannot be used for this setup.
echo After installation, open a new terminal and check: py -3.13 --version
echo See README.md for installation instructions.
goto fail

:invalid_venv
echo The existing .venv is incomplete or incompatible with this Windows setup.
if exist ".venv\bin\python.exe" echo Found .venv\bin\python.exe; MSYS2/MinGW environments use a different layout.
echo Install standard Windows CPython 3.12 or 3.13 x64, then rename .venv to an unused backup name and rerun setup.cmd.
echo The existing environment has been kept. See README.md for details.

:fail
echo Setup failed.
pause
exit /b 1
