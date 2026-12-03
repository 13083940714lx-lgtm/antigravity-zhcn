@echo off
chcp 65001 >nul
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\launcher\Setup-OneClick.ps1" -Toolbox %*
