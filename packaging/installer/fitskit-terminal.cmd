@echo off
rem The "fitskit terminal" app: a command window where the fitskit command works.
title fitskit terminal
set "PATH=%~dp0;%PATH%"
cd /d "%USERPROFILE%\Documents"
echo.
echo   fitskit terminal  -  type a command and press Enter.
echo.
echo     fitskit --help             list every command
echo     fitskit COMMAND --help     explain one command, with an example
echo     fitskit sample practice    make practice data to try things on
echo     fitskit manual             open the user manual
echo.
cmd /k
