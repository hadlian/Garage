@echo off
rem garage — one entry point.
rem
rem   garage                      opens the window (no console left behind)
rem   garage build --all          runs garage.py build --all
rem   garage status z4            ...and every other garage.py command
rem
rem One file because Windows filenames are case-insensitive: Garage.cmd and
rem garage.cmd cannot both exist, so the name has to serve both. Asked for
rem nothing, it does the thing you cannot ask for on a command line.

setlocal
set "HERE=%~dp0"

if "%~1"=="" goto window

rem ---- with arguments: the command line, in this console, exit code intact
where python >nul 2>&1
if errorlevel 1 goto nopython_cli
python "%HERE%garage.py" %*
exit /b %errorlevel%

rem ---- with none: the window, detached from any console
:window
where pythonw >nul 2>&1
if errorlevel 1 goto window_fallback
start "" pythonw "%HERE%garage_app.py"
exit /b 0

:window_fallback
where python >nul 2>&1
if errorlevel 1 goto nopython_window
python "%HERE%garage_app.py"
exit /b %errorlevel%

:nopython_cli
echo Python was not found on PATH.
echo Install Python 3 from python.org, then:  python garage.py --help
exit /b 1

:nopython_window
echo Python was not found on PATH.
echo Install Python 3 from python.org, or run:  python garage_app.py
pause
exit /b 1
