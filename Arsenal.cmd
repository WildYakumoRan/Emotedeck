@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
py -3.11 -B studio.py --open --arsenal
if errorlevel 1 pause
