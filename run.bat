@echo off
cd /d "%~dp0"
if not exist "原始数据" mkdir "原始数据"
if not exist "输出" mkdir "输出"
python run.py %*
if errorlevel 1 pause
