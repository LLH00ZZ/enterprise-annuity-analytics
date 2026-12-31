@echo off
setlocal
chcp 65001 >nul
title 企业年金智能问数 2.22
set "PY=%~dp0..\..\environment\.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo 找不到environment 的 Python 虚拟环境，请检查实习目录是否完整。
    pause
    exit /b 1
)
"%PY%" -B -X utf8 "%~dp0retrieval\desktop.py" --mode enabled --planner v3 %*
if errorlevel 1 (
    echo 启动未完成，请查看上方提示和本目录的 README.md。
    pause
    exit /b 1
)
endlocal
