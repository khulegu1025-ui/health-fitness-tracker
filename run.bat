@echo off
rem ---------------------------------------------------------------------------
rem  Health & Fitness Tracker - one-click start for Windows.
rem  First run: creates a virtual environment in .venv and installs the
rem  requirements. Later runs start the app straight away.
rem  Extra arguments are passed on, e.g.  run.bat --db data\demo.db --seed
rem ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating a virtual environment in .venv ...
    py -3 -m venv .venv 2>nul || python -m venv .venv
    if not exist ".venv\Scripts\python.exe" goto nopython
)

if not exist ".venv\requirements-installed.txt" (
    echo Installing the requirements ...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto pipfail
    echo installed> ".venv\requirements-installed.txt"
)

".venv\Scripts\python.exe" main.py %*
exit /b %errorlevel%

:nopython
echo.
echo Python 3.10 or newer was not found.
echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
pause
exit /b 1

:pipfail
echo.
echo Installing the requirements failed. Check your internet connection and run this file again.
pause
exit /b 1
