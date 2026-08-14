@echo off
rem Log report — pick a MoTeC .ld or an AiM .xrk, get an HTML page.
rem
rem   "Log Report.cmd"                  opens the window
rem   "Log Report.cmd" <file> [out]     runs the report straight from a console
rem
rem The window is analysis/log_app.py; it runs analysis/log_report.py as a
rem subprocess and shows the command line, so nothing here can produce a report
rem you could not have produced yourself.

setlocal
set "HERE=%~dp0"

where pythonw >nul 2>&1 && set "PYW=pythonw" || set "PYW=python"
where python  >nul 2>&1 || (
  echo Python 3 was not found on PATH.
  echo Install it from python.org — tkinter ships with that installer.
  exit /b 1
)

if "%~1"=="" (
  rem no console left behind for the window
  start "" %PYW% "%HERE%analysis\log_app.py"
  exit /b 0
)

python "%HERE%analysis\log_report.py" %*
exit /b %ERRORLEVEL%
