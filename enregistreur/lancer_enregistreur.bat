@echo off
setlocal
title Cockpit - Enregistreur
rem ---------------------------------------------------------------------------
rem Lance l'enregistreur Cockpit (double-clic).
rem Tant que cette fenetre est ouverte, les vols MSFS 2024 sont enregistres et
rem envoyes a Cockpit. On peut le lancer avant ou apres MSFS : il attend le
rem simulateur tout seul. Arret : voir le message affiche.
rem Python : COCKPIT_PYTHON (variable d'environnement) si definie ; sinon un
rem environnement propre a Cockpit (.venv, dans ce dossier), cree au premier
rem lancement avec le Python installe sur ce PC. Rien n'est modifie ailleurs.
rem ---------------------------------------------------------------------------

set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
cd /d "%~dp0"

if exist "lancer_enregistreur.py" goto adresse
echo ERREUR : lancer_enregistreur.py introuvable dans %CD%
echo Le fichier zip n'a pas ete extrait : clic droit sur le zip, "Extraire
echo tout", puis lancer ce fichier depuis le dossier extrait.
pause
exit /b 1

:adresse
if exist ".env" goto python
echo Adresse du site Cockpit, comme dans votre navigateur.
echo Exemple : http://192.168.1.20:8102
set "ADRESSE="
set /p "ADRESSE=Adresse : "
if not defined ADRESSE goto adresse
>".env" echo COCKPIT_URL=%ADRESSE%

:python
set "PY=%COCKPIT_PYTHON%"
if defined PY goto python_impose
set "PY=%~dp0.venv\Scripts\python.exe"
if exist "%PY%" goto bibliotheque
set "BASE=py -3"
py -3 -c "import sys; sys.exit(sys.maxsize < 2**32)" >nul 2>&1
if not errorlevel 1 goto environnement
set "BASE=python"
python -c "import sys; sys.exit(sys.maxsize < 2**32)" >nul 2>&1
if not errorlevel 1 goto environnement
echo ERREUR : aucun Python 64 bits trouve sur ce PC.
echo Installez-le : ouvrez le Terminal Windows et collez cette ligne :
echo     winget install -e --id Python.Python.3.13
echo puis fermez cette fenetre et relancez ce fichier.
pause
exit /b 1

:python_impose
if exist "%PY%" goto lancement
echo ERREUR : Python introuvable : %PY%
echo Corrigez la variable d'environnement COCKPIT_PYTHON, ou supprimez-la.
pause
exit /b 1

:environnement
echo Premier lancement : preparation de Python, une minute environ...
%BASE% -m venv ".venv"
if not errorlevel 1 goto bibliotheque
echo ERREUR : l'environnement Python n'a pas pu etre cree ^(message ci-dessus^).
pause
exit /b 1

:bibliotheque
"%PY%" -c "import importlib.util as u, sys; sys.exit(u.find_spec('SimConnect') is None)"
if not errorlevel 1 goto lancement
echo Installation de la bibliotheque SimConnect ^(Internet necessaire^)...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if not errorlevel 1 goto lancement
echo ERREUR : SimConnect n'a pas pu etre installe ^(message ci-dessus^).
echo Verifiez la connexion Internet, puis relancez ce fichier.
pause
exit /b 1

:lancement
echo ============================================================
echo  Cockpit - enregistreur de vols
echo.
echo  Tant que cette fenetre est ouverte, vos vols MSFS sont
echo  enregistres et envoyes a Cockpit. Lancez MSFS avant ou apres.
echo.
echo  Pour arreter : Ctrl+C ^(repondre O si Windows demande^),
echo  ou fermer la fenetre. Un vol en cours est alors retrouve au
echo  lancement suivant : au plus 30 secondes sont perdues.
echo ============================================================
echo.

"%PY%" lancer_enregistreur.py %*
set "CODE=%ERRORLEVEL%"

echo.
if not "%CODE%"=="0" (
    echo L'enregistreur s'est arrete avec le code %CODE%.
    echo Voir le message ci-dessus et le fichier journal\enregistreur.log
    pause
)
exit /b %CODE%
