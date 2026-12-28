@echo off
rem Double-cliquer sur ce fichier met a jour et ouvre l'assistante (voir scripts/lancer.py).
title Assistante CEMAC
cd /d "%~dp0"
set "PY=python"
rem .venv n'est retenu que si les dependances y sont : sinon on les telechargerait en double.
if exist ".venv\Scripts\python.exe" ".venv\Scripts\python.exe" -c "import sys, importlib.util as u; sys.exit(not all(map(u.find_spec, ['uvicorn', 'langchain_core'])))" && set "PY=.venv\Scripts\python.exe"
rem Une seule ligne : la mise a jour peut remplacer ce fichier pendant qu'il s'execute.
"%PY%" scripts\lancer.py %* || (pause & exit /b 1) & exit /b 0
