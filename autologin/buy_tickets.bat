@echo off
rem  buy_tickets.bat            fill + verify cart, then asks you to type BUY
rem  buy_tickets.bat --dry-run  fill + verify only
cd /d "%~dp0"
python buy_tickets.py %*
pause
