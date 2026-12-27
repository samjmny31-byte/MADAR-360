@echo off
setlocal
python -I "%~dp0install.py"
if errorlevel 1 echo Setup failed. Existing workspaces have not been replaced.
pause
