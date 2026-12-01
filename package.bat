@echo off
rem MTAC package builder (MAC-APP-011: zip with bundled runtime, no PyInstaller); logic lives in tools\dev.py.
rem Usage: package.bat [--runtime DIR] [--out DIR] [--allow-dirty]
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  popd
  exit /b 1
)
".venv\Scripts\python.exe" -I "%~dp0tools\dev.py" package %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
