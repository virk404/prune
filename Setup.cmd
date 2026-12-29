@echo off
setlocal
cd /d "%~dp0"
echo.
echo   Prune setup
echo   -----------
echo.
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
  echo   Python 3.10 or newer was not found.
  echo   Install it from https://www.python.org/downloads/ ^(tick "Add to PATH"^) and run Setup.cmd again.
  echo.
  pause
  exit /b 1
)
echo   Python is ready. Core features need nothing else.
echo.
echo   Optional packages make two scanners stronger:
echo     Pillow  - photo duplicates and blur detection
echo     pypdf   - full PDF inspection and cleaned PDF copies
echo.
choice /m "Install the optional packages now (needs internet once)"
if errorlevel 2 goto skip
%PY% -m pip install -r requirements-optional.txt
if errorlevel 1 (
  echo.
  echo   Optional install did not finish. No problem - Prune still works without them.
)
:skip
echo.
%PY% -c "import PIL" 2>nul
if errorlevel 1 (echo   Pillow: not installed - the Photos tab will be skipped) else (echo   Pillow: ready)
%PY% -c "import pypdf" 2>nul
if errorlevel 1 (echo   pypdf: not installed - PDFs are listed but cannot be cleaned) else (echo   pypdf: ready)
echo.
echo   Done. Double-click Prune.cmd to open Prune in your browser.
echo.
pause
