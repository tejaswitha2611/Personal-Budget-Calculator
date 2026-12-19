@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    where python >nul 2>&1
    if errorlevel 1 (
        py -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
echo Open http://127.0.0.1:5000 in your browser.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto error
goto end
:error
echo Could not launch. See the message above and the README.
pause
:end
