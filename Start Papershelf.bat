@echo off
rem Double-click this file to open your library. The first time, it installs what it needs.
setlocal
title Papershelf
set "ENV=%LOCALAPPDATA%\PapershelfApp"
set "RUN=%LOCALAPPDATA%\PapershelfApp\Scripts\python.exe"
if not exist "%~dp0pyproject.toml" goto notunzipped
cd /d "%USERPROFILE%"
set "RUNW=%LOCALAPPDATA%\PapershelfApp\Scripts\pythonw.exe"
set "PY="
py -3 -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>nul && set "PY=python"
if not defined PY goto nopython
if exist "%RUN%" goto check
echo Preparing Papershelf. This happens once and takes a few minutes.
%PY% -m venv "%ENV%"
if not exist "%RUN%" goto failed
:check
rem -I: look only at what is installed, never at the unzipped folder
"%RUN%" -I -c "import sys,papershelf,pypdfium2,pikepdf,PIL,numpy,reportlab,openpyxl,sympy;sys.exit(papershelf.__version__!='2.24.0')" >nul 2>nul
if not errorlevel 1 goto open
echo Installing Papershelf 2.24.0. This needs the internet and can take a few minutes...
"%RUN%" -m pip install --quiet --disable-pip-version-check --upgrade "%~dp0."
"%RUN%" -I -c "import sys,papershelf,pypdfium2,pikepdf,PIL,numpy,reportlab,openpyxl,sympy;sys.exit(papershelf.__version__!='2.24.0')"
if errorlevel 1 goto failed
"%RUN%" -I -m papershelf shortcut >nul 2>nul
echo Done. From now on, use the Papershelf icon on your desktop. This window closes by itself.
:open
rem pythonw: no black window stays open
start "" "%RUNW%" -I -m papershelf app %*
exit /b
:notunzipped
echo Please unzip the whole file first: right-click papershelf.zip, choose Extract All,
echo then double-click Start Papershelf in the new folder.
pause
exit /b 1
:nopython
echo Python 3.10 or later was not found.
echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then double-click this file again.
pause
exit /b 1
:failed
echo.
echo The installation did not finish. Check your internet connection and double-click this file again.
echo If it fails again, take a picture of this window.
pause
exit /b 1
