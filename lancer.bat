@echo off
rem Lance le backend sur http://localhost:8000
cd /d "%~dp0backend"
set "VENV=%LOCALAPPDATA%\medtwin-venv"
if exist "%VENV%\Scripts\python.exe" goto installer

set "PY="
for %%V in (312 313 314 311 310) do if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
if defined PY goto creer
python -c "import venv" >nul 2>nul && set "PY=python"
if defined PY goto creer
py -3 -c "import venv" >nul 2>nul && set "PY=py -3"
if defined PY goto creer
echo Python n'est pas installe. Ouvrez un terminal et tapez :
echo   winget install -e --id Python.Python.3.12
echo Puis relancez ce fichier.
pause
goto :eof

:creer
echo Preparation de Python...
%PY% -m venv "%VENV%"
if errorlevel 1 goto erreur

:installer
echo Installation des bibliotheques, quelques minutes la premiere fois...
"%VENV%\Scripts\python.exe" -m pip install -q -r requirements.txt
if errorlevel 1 goto erreur
if exist "..\frontend\dist\index.html" goto base
rem Interface pas encore compilee : il faut Node.js une seule fois
where npm >nul 2>nul || goto sansnode
echo Compilation de l'interface, une seule fois...
pushd ..\frontend
call npm ci --no-audit --no-fund && call npm run build
popd
if not exist "..\frontend\dist\index.html" goto erreur
:base
if not exist medtwin.db "%VENV%\Scripts\python.exe" -m app.init_demo
if errorlevel 1 goto erreur
rem Pour la demo, les delais de relance des urgences sont divises par 10
set MEDTWIN_DEMO=1
echo Serveur : http://localhost:8000   (Ctrl+C pour arreter)
"%VENV%\Scripts\python.exe" -m uvicorn app.main:app --port 8000
pause
goto :eof

:sansnode
echo Node.js est necessaire une fois pour compiler l'interface. Ouvrez un terminal et tapez :
echo   winget install -e --id OpenJS.NodeJS.LTS
echo Puis relancez ce fichier. Autre solution : docker compose up --build
pause
goto :eof

:erreur
echo Une etape a echoue. Envoyez une capture du message ci-dessus.
pause
