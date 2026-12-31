@echo off
setlocal
title Generateur Logement - test local
pushd "%~dp0" || exit /b 1

echo === Generateur Logement - test local ===
if not exist "app.py" goto :echec

set "PYTHON_CMD=py -3"
%PYTHON_CMD% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if errorlevel 1 (
    set "PYTHON_CMD=python"
    python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
    if errorlevel 1 (
        echo Python 3.10 ou plus recent est necessaire pour le test local.
        goto :echec
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo Creation d'un environnement Python local...
    %PYTHON_CMD% -m venv ".venv"
    if errorlevel 1 goto :echec
)

".venv\Scripts\python.exe" -c "import flask" >nul 2>&1
if errorlevel 1 (
    echo Installation de Flask. Une connexion Internet est necessaire.
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :echec
)

echo.
echo Adresse de test : http://127.0.0.1:8765/
echo Gardez cette fenetre ouverte. Pour arreter le serveur, faites Ctrl+C.
echo.
".venv\Scripts\python.exe" app.py --ouvrir
if errorlevel 1 goto :echec
popd
exit /b 0

:echec
echo.
echo Le lancement a echoue. Consultez le message ci-dessus.
pause
popd
exit /b 1
