@echo off
setlocal
title Strava - soukromy lokalni prohlizec
where uv >nul 2>nul
if not errorlevel 1 (
  uv run --no-project python "%~dp0viewer\local_server.py"
  exit /b
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0viewer\local_server.py"
  exit /b
)
echo Pro mapovy podklad je potreba Python 3 nebo uv. Primo HTML funguje bez nich.
pause
