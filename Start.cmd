@echo off
setlocal
chcp 65001 >nul
title BankFlow
cd /d "%~dp0"
py -3 -V >nul 2>&1
if not errorlevel 1 goto launcher
python -V >nul 2>&1
if not errorlevel 1 goto python
echo Установите Python 3.10 или новее и повторите запуск.
pause
exit /b 1
:launcher
py -3 app.py --open
if errorlevel 1 pause
exit /b
:python
python app.py --open
if errorlevel 1 pause
endlocal
