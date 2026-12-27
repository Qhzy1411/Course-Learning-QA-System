@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || goto fail

echo [1/3] Checking Python and virtual environment...
if exist ".venv" goto check_venv

py -3.12 -I "tools\windows_python.py" >nul 2>&1
if not errorlevel 1 goto create_with_launcher
for /f "delims=" %%P in ('where.exe python 2^>nul') do (
 "%%P" -I "tools\windows_python.py" >nul 2>&1
 if not errorlevel 1 (
  set "SETUP_PYTHON=%%P"
  goto create_with_python
 )
)
goto missing_python

:create_with_launcher
py -3.12 -I -m venv .venv || goto fail
goto check_venv

:create_with_python
"%SETUP_PYTHON%" -I -m venv .venv || goto fail

:check_venv
if not exist ".venv\Scripts\python.exe" goto invalid_venv
".venv\Scripts\python.exe" -I "tools\windows_python.py" --venv || goto invalid_venv

echo [2/3] Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt -r requirements-model.txt -r requirements-dev.txt || goto fail
echo [3/3] Downloading and verifying models...
".venv\Scripts\python.exe" -m tools.get_learning_models || goto fail
echo Ready.
pause
exit /b 0

:missing_python
echo No compatible Python found. Install standard Windows CPython 3.12 x64.
echo MSYS2/MinGW Python and other Python versions cannot be used for this setup.
echo After installation, open a new terminal and check: py -3.12 --version
echo See README.md for installation instructions.
goto fail

:invalid_venv
echo The existing .venv is incomplete or incompatible with this Windows setup.
if exist ".venv\bin\python.exe" echo Found .venv\bin\python.exe; MSYS2/MinGW environments use a different layout.
echo Install standard Windows CPython 3.12 x64, then rename .venv to an unused backup name and rerun setup.cmd.
echo The existing environment has been kept. See README.md for details.

:fail
echo Setup failed.
pause
exit /b 1
