@echo off
rem MTAC install from an extracted package (MAC-APP-011). Uses the bundled runtime; tools\dev.py does the work.
rem Usage: install.bat [--recreate]
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist "runtime\python\python.exe" (
  echo [FAIL] runtime\python is missing. Extract the whole zip first, then run install.bat again.
  popd
  exit /b 10
)
"runtime\python\python.exe" -I "%~dp0tools\dev.py" verify
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" goto done
"runtime\python\python.exe" -I "%~dp0tools\dev.py" setup --python "%~dp0runtime\python\python.exe" --profile core --no-test %*
set "RESULT=%ERRORLEVEL%"
:done
popd
exit /b %RESULT%
