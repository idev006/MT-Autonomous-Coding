@echo off
rem MTAC QUICK product tests (offline) (blueprint 4.7 wrapper; logic lives in tools\dev.py).
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  popd
  exit /b 1
)
".venv\Scripts\python.exe" -I "%~dp0tools\dev.py" test %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
