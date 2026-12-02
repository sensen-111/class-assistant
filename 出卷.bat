@echo off
cd /d "%~dp0"
python paper.py %1
if errorlevel 1 pause
