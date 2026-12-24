@echo off
chcp 65001 >nul
cd /d "%~dp0.."
python -m kanong_data loop --interval 60
pause
