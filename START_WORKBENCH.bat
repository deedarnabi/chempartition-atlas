@echo off
title ChemPartition Atlas
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv
  if errorlevel 1 goto :failed
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

".venv\Scripts\python.exe" -m streamlit run app.py
goto :eof

:failed
echo.
echo ChemPartition Atlas could not be started. Please copy the error message above.
pause

