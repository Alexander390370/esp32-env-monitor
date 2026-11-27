@echo off
chcp 936 >nul
title 温湿度监测网络 - 服务端
echo ============================================================
echo   校园温湿度监测网络 - PC 服务端
echo ============================================================
echo.

cd /d "%~dp002_服务端"

set PY=
if exist "C:\Users\34246\AppData\Local\Programs\Python\Python312\python.exe" (
    set PY=C:\Users\34246\AppData\Local\Programs\Python\Python312\python.exe
) else (
    where python >nul 2>&1
    if not errorlevel 1 set PY=python
)

if "%PY%"=="" (
    echo [错误] 找不到 Python
    echo 请安装 Python 3.8+ 或修改本脚本里的路径
    pause
    exit /b 1
)

echo [1/2] Python: %PY%
echo [2/2] 启动服务端...
echo.
echo 提示：服务端会显示本机的局域网 IP，
echo       需要把这个 IP 填到固件的 SERVER_URL 里。
echo.

"%PY%" env_server.py

pause
