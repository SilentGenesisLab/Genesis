@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0launch.ps1" %*
set "GenesisExit=%errorlevel%"
if not "%GenesisExit%"=="0" pause
endlocal & exit /b %GenesisExit%
