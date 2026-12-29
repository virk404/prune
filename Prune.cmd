@echo off
rem ============================================================================
rem  Prune - Prune.cmd
rem
rem  Double-click this file to open Prune.
rem
rem  What it does: runs "python prune.py", which starts a small web server on
rem  127.0.0.1 (this PC only) and opens your browser at http://127.0.0.1:8765.
rem  If that port is busy, Prune picks the next free one. Leave this window
rem  open while you use Prune; close it (or press Ctrl+C) to stop the app.
rem
rem  It is a plain text file - open it in Notepad to read every line.
rem  If Windows shows "Windows protected your PC", choose "More info" ->
rem  "Run anyway". You can also skip the launchers and run:  python prune.py
rem
rem  Using the single-file Prune.exe download? You do not need this file.
rem ============================================================================
setlocal
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% prune.py %*
if errorlevel 1 pause
