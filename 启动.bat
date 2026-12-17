@echo off
setlocal
cd /d "%~dp0"
title QQChatAnalyzer

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" app.py
    goto :finish
)

where py >nul 2>nul
if not errorlevel 1 (
    py -3 --version >nul 2>nul
    if not errorlevel 1 (
        py -3 app.py
        goto :finish
    )
)

where python >nul 2>nul
if not errorlevel 1 (
    python --version >nul 2>nul
    if not errorlevel 1 (
        python app.py
        goto :finish
    )
)

echo Python 3 was not found. Install Python 3 or create the .venv folder first.
set "EXIT_CODE=1"
goto :pause

:finish
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" echo The application exited with an error.

:pause
echo.
pause
exit /b %EXIT_CODE%
