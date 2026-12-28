@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PY=01-Check\Python\python.exe"
if not exist "%PY%" (
 echo Требуется полный локальный комплект. См. 00-START.txt
 echo Full offline bundle required. See 00-START.txt
 popd
 exit /b 2
)
"%PY%" -I -B -X utf8 -u scripts\runner.py "%~1" "%~2"
set "result=%errorlevel%"
popd
if "%~1"=="" pause
exit /b %result%
