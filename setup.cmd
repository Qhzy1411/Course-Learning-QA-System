@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 py -3.12 -m venv .venv 2>nul || python -m venv .venv || goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt -r requirements-model.txt -r requirements-dev.txt || goto fail
".venv\Scripts\python.exe" -m tools.get_learning_models || goto fail
echo Ready.
pause
exit /b 0
:fail
echo Setup failed.
pause
exit /b 1
