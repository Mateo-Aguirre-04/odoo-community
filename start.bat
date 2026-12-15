@echo off
cd /d "%~dp0"
docker info >nul 2>&1 || (echo Docker is not running. Start Docker Desktop and try again. & pause & exit /b 1)
docker compose up -d --build || (pause & exit /b 1)
set PORT=8069
if exist .env for /f "tokens=2 delims==" %%a in ('findstr /b "ODOO_PORT=" .env') do set PORT=%%a
timeout /t 5 /nobreak >nul
start http://localhost:%PORT%
