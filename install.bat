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
if errorlevel 1 (
    echo.
    pause
    exit /b 1
)
echo.
set "LAUNCH=Y"
set /p "LAUNCH=Launch Antigravity via the multi-proxy launcher now (ready for normal Google sign-in)? [Y/n]: "
if /I not "%LAUNCH%"=="N" (
    set "SCRIPT=%LOCALAPPDATA%\AntigravityProxyLauncher\Start-Antigravity.ps1"
    if not exist "!SCRIPT!" set "SCRIPT=%~dp0tools\launcher\Start-Antigravity.ps1"
    start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "!SCRIPT!"
)
