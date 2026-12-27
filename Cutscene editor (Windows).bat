@echo off
title WW-STB-Cutscene-Editor
echo WW-STB-Cutscene-Editor
echo.
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY (
  echo This tool needs Python. You can get it for free at python.org, then start this again.
  goto done
)
%PY% "%~dp0program files\cutscene_editor.py" %*
:done
echo.
pause
