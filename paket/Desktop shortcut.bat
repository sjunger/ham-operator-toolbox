@echo off
rem HAM Operator Toolbox: puts a shortcut to the program on the desktop of the current user.
setlocal
set "PROGRAMM=%~dp0HAM Operator Toolbox\HAM Operator Toolbox.exe"
if not exist "%PROGRAMM%" (
  echo The program was not found: %PROGRAMM%
  echo Please unzip the whole ZIP file first and run this file in the unpacked folder.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = [Environment]::GetFolderPath('Desktop');" ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'HAM Operator Toolbox.lnk'));" ^
  "$s.TargetPath = $env:PROGRAMM;" ^
  "$s.WorkingDirectory = Split-Path $env:PROGRAMM;" ^
  "$s.Description = 'HAM Operator Toolbox';" ^
  "$s.Save()"
if errorlevel 1 (
  echo The shortcut could not be created.
) else (
  echo The shortcut "HAM Operator Toolbox" is now on your desktop.
)
pause
