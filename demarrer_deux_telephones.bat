@echo off
rem Ouvre deux fois le meme telephone : un pour le medecin, un pour le patient.
rem Mode lecture seule : ce qui est fait dedans (connexion) est oublie a la fermeture.
if not defined ANDROID_HOME set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
if not exist "%ANDROID_HOME%\emulator\emulator.exe" goto absent
set "PATH=%ANDROID_HOME%\platform-tools;%PATH%"
rem L'application compilee par installer_android.bat
set "APK="
for /f "delims=" %%F in ('dir /s /b "%LOCALAPPDATA%\medtwin-android-build\app-debug.apk" 2^>nul') do set "APK=%%F"
if not defined APK echo Application compilee introuvable : lancez d'abord installer_android.bat
set "AVD="
for %%F in ("%USERPROFILE%\.android\avd\*.ini") do if not defined AVD set "AVD=%%~nF"
if not "%~1"=="" set "AVD=%~1"
if not defined AVD goto absent
echo Fermeture des emulateurs ouverts...
call :fermer
rem Presse-papiers vide : sinon le clavier Android propose son contenu devant tout le monde
echo off | clip
set "REGLAGE=%USERPROFILE%\.android\avd\%AVD%.avd\emulator-user.ini"
if exist "%REGLAGE%" (
  >"%REGLAGE%" echo window.x = 20
  >>"%REGLAGE%" echo window.y = 20
  >>"%REGLAGE%" echo window.scale = 0.270000
)
echo Telephone 1...
call :ouvrir 5554
echo Telephone 2...
call :ouvrir 5556
rem Le reseau du telephone arrive parfois apres l'application : on la rouvre une fois pour qu'elle se recharge
timeout /t 6 /nobreak >nul
for %%P in (5554 5556) do adb -s emulator-%%P shell am start -n tn.medtwin.patient/.MainActivity >nul 2>nul
echo.
echo Les deux telephones sont prets. Le second est cache derriere le premier s'ils se superposent.
echo Connectez medecin@medtwin.test sur l'un et salah@medtwin.test sur l'autre.
pause
goto :eof

:ouvrir
start "Telephone MedTwin %1, ne pas fermer" /min cmd /c ""%ANDROID_HOME%\emulator\emulator.exe" -avd "%AVD%" -port %1 -read-only -no-snapshot -gpu host -timezone Africa/Tunis >nul 2>&1"
set /a ESSAIS=0
:attente
timeout /t 3 /nobreak >nul
set /a ESSAIS+=1
if %ESSAIS% GTR 80 goto lent
adb -s emulator-%1 shell getprop sys.boot_completed 2>nul | find "1" >nul
if errorlevel 1 goto attente
adb -s emulator-%1 shell pm path android 2>nul | find "package:" >nul
if errorlevel 1 goto attente
rem Ce mode repart d'une copie ancienne du telephone : on y remet la derniere version de l'application
if defined APK adb -s emulator-%1 install -r -g "%APK%" <nul >nul 2>nul
adb -s emulator-%1 shell pm path tn.medtwin.patient 2>nul | find "package:" >nul
if errorlevel 1 goto attente
timeout /t 3 /nobreak >nul
adb -s emulator-%1 shell am start -n tn.medtwin.patient/.MainActivity >nul 2>nul
echo   pret.
goto :eof
:lent
echo   Ce telephone ne demarre pas. Le PC manque peut-etre de memoire : fermez des programmes et relancez.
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
