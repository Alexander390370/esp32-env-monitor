@echo off
chcp 936 >nul
title 温湿度监测网络 - 编译烧录
echo ============================================================
echo   项目三固件编译与烧录
echo ============================================================
echo.
echo   角色说明：
echo     node    = 纯节点（只发数据，不连 WiFi）
echo     gateway = 网关兼节点（收数据 + 自己采集 + WiFi 上传）
echo.

set /p ROLE=请输入角色（node 或 gateway）:
if /i "%ROLE%"=="node" goto :ok
if /i "%ROLE%"=="gateway" goto :ok
echo [错误] 角色只能是 node 或 gateway
pause
exit /b 1

:ok
echo.
echo [1/3] 检测串口...
mode | findstr "COM"
echo.
set /p COMPORT=请输入串口号（如 COM14）:

cd /d "%~dp001_固件源码"

echo.
echo [2/3] 编译 %ROLE% 版本...
pio run -e %ROLE%
if errorlevel 1 (
    echo [错误] 编译失败
    pause
    exit /b 1
)

echo.
echo [3/3] 烧录到 %COMPORT% ...
pio run -e %ROLE% -t upload --upload-port %COMPORT%
if errorlevel 1 (
    echo [错误] 烧录失败
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   烧录成功！
echo ============================================================
pause
