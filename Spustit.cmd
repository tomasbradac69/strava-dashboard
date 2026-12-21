@echo off
setlocal
cd /d "%~dp0"
title Strava - vytvorit lokalni prehled
where uv >nul 2>nul
if errorlevel 1 (
  echo Chybi nastroj uv. Nainstalujte jej podle README a spustte tento soubor znovu.
  pause
  exit /b 1
)
uv run --locked python app\gui.py
if errorlevel 1 pause
