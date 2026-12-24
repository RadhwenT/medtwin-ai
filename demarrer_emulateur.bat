@echo off
rem Demarre l'emulateur a froid : evite l'ecran noir du demarrage rapide
if not defined ANDROID_HOME set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
if not exist "%ANDROID_HOME%\emulator\emulator.exe" goto absent
set "PATH=%ANDROID_HOME%\platform-tools;%PATH%"
set "AVD="
echo Telephones disponibles :
for %%F in ("%USERPROFILE%\.android\avd\*.ini") do (
  echo   %%~nF
  if not defined AVD set "AVD=%%~nF"
)
if not "%~1"=="" set "AVD=%~1"
if not defined AVD goto absent
echo Fermeture de l'emulateur ouvert, s'il y en a un...
call :fermer
echo Demarrage de %AVD%, une a deux minutes...
rem Position et taille de la fenetre par defaut : elle ne sort plus de l'ecran
set "REGLAGE=%USERPROFILE%\.android\avd\%AVD%.avd\emulator-user.ini"
if exist "%REGLAGE%" (
  >"%REGLAGE%" echo window.x = 20
  >>"%REGLAGE%" echo window.y = 20
  >>"%REGLAGE%" echo window.scale = 0.270000
)
start "Telephone MedTwin, ne pas fermer" /min cmd /c ""%ANDROID_HOME%\emulator\emulator.exe" -avd "%AVD%" -no-snapshot-load -no-snapshot-save -gpu host -timezone Africa/Tunis >nul 2>&1"
adb wait-for-device
:attente
timeout /t 3 /nobreak >nul
adb shell getprop sys.boot_completed 2>nul | find "1" >nul
if errorlevel 1 goto attente
adb shell am start -n tn.medtwin.patient/.MainActivity
echo Telephone pret.
pause
goto :eof

:absent
echo Aucun emulateur trouve. Creez-en un dans Android Studio, Device Manager.
pause
goto :eof

:fermer
rem Arret propre : sinon l'application qui vient d'etre installee est perdue
for /f "skip=1 tokens=1,2" %%A in ('adb devices') do if "%%B"=="device" (
  adb -s %%A shell sync <nul >nul 2>nul
  adb -s %%A emu kill <nul >nul 2>nul
)
rem La fermeture propre prend jusqu'a une minute : on attend, et on ne force qu'apres 90 secondes
set /a FIN=0
:ferme
tasklist /fi "imagename eq qemu-system-x86_64.exe" 2>nul | find /i "qemu" >nul
if errorlevel 1 goto :eof
timeout /t 3 /nobreak >nul
set /a FIN+=1
if %FIN% LSS 30 goto ferme
taskkill /f /im qemu-system-x86_64.exe >nul 2>nul
timeout /t 3 /nobreak >nul
goto :eof
