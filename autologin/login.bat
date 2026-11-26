@echo off
rem Double-click to sign in with .env, or run:  login.bat --env .env.facebook
cd /d "%~dp0"
python login.py %*
if errorlevel 1 pause
