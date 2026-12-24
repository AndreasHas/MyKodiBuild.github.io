@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Menu-Test.ps1" -Mode Install
set "rc=%ERRORLEVEL%"
echo.
pause
exit /b %rc%
