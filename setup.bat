@echo off
rem MTAC developer setup (blueprint 4.7). Locates Python 3.13 x64 only; tools\dev.py does everything else.
rem Usage: setup.bat [--python "C:\path\python.exe"] [--recreate] [--profile core|dev|packaging]
rem                  [--wheelhouse DIR] [--no-test]
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "MTAC_PY="
if /i not "%~1"=="--python" goto find
if "%~2"=="" (
  echo [FAIL] --python needs a path to python.exe
  popd
  exit /b 2
)
set "MTAC_PY=%~2"
goto run
:find
for /f "delims=" %%i in ('py -3.13 -c "import sys;print(sys.executable)" 2^>nul') do set "MTAC_PY=%%i"
if defined MTAC_PY goto run
for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "MTAC_PY=%%i"
if defined MTAC_PY goto run
echo [FAIL] Python 3.13 x64 was not found (tried: py -3.13, python).
echo        Install Python 3.13 x64, then run: setup.bat --python "C:\path\to\python.exe"
popd
exit /b 10
:run
if not exist "%MTAC_PY%" (
  echo [FAIL] interpreter not found: "%MTAC_PY%"
  popd
  exit /b 10
)
"%MTAC_PY%" -I "%~dp0tools\dev.py" setup %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
