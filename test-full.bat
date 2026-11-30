@echo off
rem MTAC FULL offline regression with evidence output (blueprint 4.7 wrapper; logic lives in lab\p01\tools\run_suite.py).
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  popd
  exit /b 1
)
".venv\Scripts\python.exe" -I "%~dp0lab\p01\tools\run_suite.py" %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
