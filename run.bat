@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
where py >nul 2>&1 && set "PY=py -3"
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    %PY% -m venv .venv || goto :fail
)
echo Checking dependencies...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r backend\requirements.txt || goto :fail
".venv\Scripts\python.exe" run.py %*
exit /b %errorlevel%
:fail
echo.
echo Setup failed. Make sure Python 3.10+ is installed and you are online for the first run.
pause
exit /b 1
