@echo off
title Trope Atlas
cd /d "%~dp0" || exit /b 1
"runtime\python.exe" -I -B -X utf8 "launch.py"
if errorlevel 1 (
    echo Trope Atlas could not start. Extract the entire ZIP and try again.
    pause
    exit /b 1
)
