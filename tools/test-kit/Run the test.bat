@echo off
title Test of Papershelf and FlowCraft
chcp 65001 >nul
set "PY=%LOCALAPPDATA%\Programs\Papershelf\python\python.exe"
if not exist "%PY%" (
  echo Papershelf is not installed here, or it is in another folder.
  pause
  exit /b 1
)
if not exist "%~dp0kit.py" (
  echo Take both files out of the ZIP first: right-click the ZIP, Extract all.
  pause
  exit /b 1
)
"%PY%" "%~dp0kit.py" %*
pause
