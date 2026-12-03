@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
set "PY="
if not "%~1"=="" set "PY=%~1"
if not defined PY (
    for /f "delims=" %%I in ('where python 2^>nul') do (
        echo %%I | find /I "\WindowsApps\" >nul || if not defined PY set "PY=%%I"
    )
)
if not defined PY (
    where py >nul 2>nul && set "PY=py"
)
if not defined PY (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if exist "%%~fD\python.exe" if not defined PY set "PY=%%~fD\python.exe"
    )
)
if not defined PY (
    echo [ERROR] Python 3.8+ not found. Please install Python from https://www.python.org/downloads/ (check "Add Python to PATH").
    pause
    exit /b 1
)
echo ============================================================
echo   Antigravity ZH-CN + Multi-Proxy Auto Launcher Installer
echo ============================================================
"%PY%" "%~dp0install.py" install --close
echo.
pause
