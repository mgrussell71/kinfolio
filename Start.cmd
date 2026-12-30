@echo off
rem KinFolio launcher. Nothing to install, no admin rights: it runs from the drive it is on.
rem   Start.cmd                opens KinFolio in a window of its own (Edge)
rem   Start.cmd --browser-tab  opens it in your default browser instead
rem   Start.cmd --no-browser   starts the app server and prints its link
rem   Start.cmd --check-update lists what is new on GitHub; --update installs it
setlocal
rem An update that was cut off between two steps: the version before it is put back.
if not exist "%~dp0app\" if exist "%~dp0app.before\" ren "%~dp0app.before" app
set /p RT=<"%~dp0app\runtime.txt"
rem One line, because an update replaces this file.
"%~dp0runtime\%RT%\python.exe" -B -m kinfolio.launch %* || pause & exit /b
