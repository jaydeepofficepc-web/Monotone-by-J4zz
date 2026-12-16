@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_windows.ps1"
if errorlevel 1 (echo. & echo Build failed - copy the lines above and send them over. & pause & exit /b 1)
pause
