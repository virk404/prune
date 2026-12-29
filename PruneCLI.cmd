@echo off
rem ============================================================================
rem  Prune - PruneCLI.cmd
rem
rem  Runs Prune's command line in this window. Examples:
rem      PruneCLI.cmd scan "%USERPROFILE%\Downloads" "%USERPROFILE%\Desktop"
rem      PruneCLI.cmd report latest --out report.md
rem      PruneCLI.cmd clean --safe            (dry run - nothing moves)
rem      PruneCLI.cmd clean --safe --yes      (moves items into quarantine)
rem      PruneCLI.cmd undo last
rem      PruneCLI.cmd --help
rem
rem  It is exactly:  python prune.py %*
rem  and it does not pause, so it is safe to call from scripts. Open this file
rem  in Notepad to read every line. If Windows shows "Windows protected your
rem  PC", choose "More info" -> "Run anyway".
rem ============================================================================
setlocal
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% prune.py %*
