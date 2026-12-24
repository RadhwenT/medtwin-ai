@echo off
rem Remet la demo a zero. Fermer lancer.bat avant.
cd /d "%~dp0backend"
"%LOCALAPPDATA%\medtwin-venv\Scripts\python.exe" -m app.init_demo
pause
