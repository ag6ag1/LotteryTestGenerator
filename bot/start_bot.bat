@echo off
rem Loto Telegram bot - keep this window open (or add it to Task Scheduler "At log on")
cd /d "%~dp0"
:loop
python telegram_bot.py
echo Bot stopped, restarting in 10 seconds...
timeout /t 10 >nul
goto loop
