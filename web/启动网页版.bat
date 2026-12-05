@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"

echo ==========================================
echo   班级小助手 · 网页版
echo ==========================================
echo.

rem ---- 1. 有没有 python ----
where python >nul 2>nul
if errorlevel 1 goto NOPYTHON

rem ---- 2. 依赖齐不齐 ----
python -c "import fastapi, uvicorn, jinja2, multipart" >nul 2>nul
if errorlevel 1 goto INSTALL

goto RUN

:NOPYTHON
echo [错误] 没找到 python。
echo.
echo 请先装 Python 3.11 或更高版本，安装时务必勾选
echo    "Add python.exe to PATH"
echo 装好并重启命令行后，再双击本文件。
echo.
pause
exit /b 1

:INSTALL
echo [提示] 缺少运行依赖，正在自动安装（需要联网，约 1-2 分钟）……
echo.
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo [错误] 依赖安装失败。请联网后手动运行：
  echo     python -m pip install -r requirements.txt
  echo 再双击本文件。
  echo.
  pause
  exit /b 1
)
echo.
echo [完成] 依赖装好了，继续启动。

:RUN
echo.
echo 正在启动……浏览器会自动打开 http://127.0.0.1:8000
echo 如果没自动打开，手动在浏览器输入这个地址。
echo 关掉这个黑窗口 = 关掉网页服务。
echo.
python app.py
if errorlevel 1 (
  echo.
  echo [错误] 程序退出了，错误信息见上面。
  echo 把上面的红字截图发给小助手。
  echo.
)
pause
