@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Dang dong goi file ZIP sach de chia se (CMATH TA Automation Hub)...
python -X utf8 scripts\package_share_zip.py
pause
