@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating a virtual environment in .venv ...
    py -3 -m venv .venv 2>nul || python -m venv .venv
    if not exist ".venv\Scripts\python.exe" goto nopython
)

fc /b requirements.txt ".venv\requirements-installed.txt" >nul 2>&1
if errorlevel 1 (
    echo Installing the requirements ...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto pipfail
    copy /y requirements.txt ".venv\requirements-installed.txt" >nul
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
