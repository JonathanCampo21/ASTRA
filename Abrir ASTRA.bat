@echo off
REM Clique duas vezes para abrir a ASTRA no navegador.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m astra servidor
if errorlevel 1 pause
