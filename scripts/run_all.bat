@echo off
chcp 65001 >nul
cd /d "%~dp0.."
:again
python run_all.py
echo.
echo [watchdog] exited (code %ERRORLEVEL%), restart in 3s...
timeout /t 3 /nobreak >nul
goto again
