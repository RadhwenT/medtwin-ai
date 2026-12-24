@echo off
rem Compile l'app Android et l'installe sur tous les emulateurs deja demarres
cd /d "%~dp0android"
set "JAVA_HOME=%ProgramFiles%\Android\Android Studio\jbr"
if not exist "%JAVA_HOME%\bin\java.exe" set "JAVA_HOME=%LOCALAPPDATA%\Programs\Android Studio\jbr"
if not exist "%JAVA_HOME%\bin\java.exe" goto studio
if not defined ANDROID_HOME set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
if not exist "%ANDROID_HOME%\platform-tools\adb.exe" goto studio
set "PATH=%ANDROID_HOME%\platform-tools;%PATH%"
set "TROUVE="
for /f "skip=1 tokens=1,2" %%A in ('adb devices') do if "%%B"=="device" set "TROUVE=1"
if not defined TROUVE goto emulateur
echo Compilation, quelques minutes la premiere fois...
call gradlew.bat installDebug
if errorlevel 1 goto erreur
for /f "skip=1 tokens=1,2" %%A in ('adb devices') do if "%%B"=="device" adb -s %%A shell am start -n tn.medtwin.patient/.MainActivity
echo MedTwin est installe et ouvert.
pause
goto :eof

:studio
echo Android Studio ou son SDK est introuvable ici.
echo Ouvrez plutot le dossier "android" dans Android Studio, puis cliquez sur Run.
pause
goto :eof

:emulateur
echo Demarrez un emulateur, attendez l'ecran d'accueil, puis relancez ce fichier.
pause
goto :eof

:erreur
echo La compilation a echoue. Envoyez une capture du message ci-dessus.
pause
