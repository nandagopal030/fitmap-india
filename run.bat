@echo off
rem FitMap India - starts the local server and opens the map in your browser.
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=py"
title FitMap India
"%PY%" server.py %*
if errorlevel 1 pause
