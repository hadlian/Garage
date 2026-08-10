@echo off
rem garage — double-click launcher for garage_app.py
rem Uses pythonw so no console window sits behind the app.

setlocal
set "HERE=%~dp0"

where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "%HERE%garage_app.py"
    exit /b 0
)

where python >nul 2>&1
if %errorlevel%==0 (
    python "%HERE%garage_app.py"
    exit /b %errorlevel%
)

echo Python was not found on PATH.
echo Install Python 3 from python.org, or run:  python garage_app.py
pause
exit /b 1
