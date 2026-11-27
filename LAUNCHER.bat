@echo off
setlocal
cd /d "%~dp0"
python "%~dp0LAUNCHER.py" %*
exit /b %ERRORLEVEL%
