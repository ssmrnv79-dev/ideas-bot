@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" bot.py
echo.
echo Бот остановлен. Нажмите любую клавишу, чтобы закрыть окно.
pause >nul
