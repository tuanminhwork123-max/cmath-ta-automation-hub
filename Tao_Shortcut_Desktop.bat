@echo off
chcp 65001 >nul
set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$appDir = $env:APP_DIR; $tmp = Join-Path $env:TEMP 'CMATH TA Hub.lnk'; $ws = New-Object -ComObject WScript.Shell; $sc = $ws.CreateShortcut($tmp); $sc.TargetPath = Join-Path $appDir 'Chay_App_Tro_Giang.bat'; $sc.WorkingDirectory = $appDir; $ico = Join-Path $appDir 'templates\assets\cmath-logo.ico'; if (Test-Path $ico) { $sc.IconLocation = $ico + ',0' }; $sc.WindowStyle = 7; $sc.Description = 'CMATH TA Automation Hub'; $sc.Save(); $desk = [Environment]::GetFolderPath('Desktop'); $dest = Join-Path $desk 'CMATH TA Hub.lnk'; [System.IO.File]::Copy($tmp, $dest, $true); Remove-Item $tmp -Force; Write-Host ('Da tao shortcut thanh cong tai: ' + $dest)"
pause
