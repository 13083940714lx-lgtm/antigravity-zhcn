@echo off
chcp 65001 >nul
setlocal
set "SCRIPT=%LOCALAPPDATA%\AntigravityProxyLauncher\Start-Antigravity.ps1"
if not exist "%SCRIPT%" set "SCRIPT=%~dp0tools\launcher\Start-Antigravity.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%SCRIPT%" -Configure
