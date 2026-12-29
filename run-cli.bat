@echo off
rem MTAC headless CLI (blueprint 4.7): one ApplicationPort call per invocation; logic lives in mtac.shells.cli.
rem Usage: run-cli.bat version ^| run start/status ^| receipt ^| events ^| approve  (run-cli.bat --help)
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  popd
  exit /b 1
)
".venv\Scripts\python.exe" -I -B -m mtac %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
