@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Dang khoi dong CMATH TA Automation Hub (Nguyen Tuan Minh)...
python -X utf8 scripts\ta_hub_app.py
if errorlevel 1 pause
