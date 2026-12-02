@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ==========================================
echo   班级小助手 · 加练卷生成
echo ==========================================
echo.

rem ① 拖拽一个 json 到本文件上：直接用它
if not "%~1"=="" (
  set "PICK=%~1"
  goto :run
)

rem ② 否则扫描「题纲」文件夹
if not exist "题纲" mkdir "题纲"
set n=0
for %%f in ("题纲\*.json") do (
  set /a n+=1
  set "F!n!=%%~nxf"
)

if %n%==0 (
  echo [提示] 「题纲」文件夹里还没有 .json 文件。
  echo        把题纲 json 放进去，或者直接把 json 拖到本文件上。
  echo        没有题纲？「题纲示例.json」可以照着改。
  echo.
  pause
  exit /b 1
)

if %n%==1 (
  set "PICK=题纲\!F1!"
  goto :run
)

echo 找到 %n% 份题纲，请选择：
echo.
for /l %%i in (1,1,%n%) do echo   %%i. !F%%i!
echo.
set /p CHOICE=输入序号后回车：
set /a IDX=CHOICE
if !IDX! LSS 1 goto :bad
if !IDX! GTR %n% goto :bad
set "PICK=题纲\!F%IDX%!"

:run
echo.
echo 正在生成：%PICK%
echo.
python paper.py "%PICK%"
if errorlevel 1 (
  echo.
  echo [出错] 请把上面这段原样截图发给小助手。
  pause
  exit /b 1
)
echo.
echo 生成完成，正在打开「输出」文件夹...
if not exist "输出" mkdir "输出"
explorer "输出"
pause
exit /b 0

:bad
echo 序号不对，已退出。
pause
exit /b 1
