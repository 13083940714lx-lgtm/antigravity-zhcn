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
    echo [错误] 未检测到可用的 Python 3.8+。请先从 https://www.python.org/downloads/ 安装 Python（勾选 Add Python to PATH）后重试。
    pause
    exit /b 1
)
echo ============================================================
echo   Antigravity 中文汉化 + 多代理自动启动（一键融合安装）
echo ============================================================
"%PY%" "%~dp0install.py" install --close
echo.
pause
