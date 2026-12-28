@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
"%~dp001-Check\Python\python.exe" -I -B -X utf8 -u "%~dp0USB\gs700_usb.py" %*
exit /b %errorlevel%
