@echo off
setlocal
cd /d "%~dp0"

set "PYEXE="
for %%P in (pythonw.exe) do if not defined PYEXE set "PYEXE=%%~$PATH:P"
if not defined PYEXE if exist "E:\python\pythonw.exe" set "PYEXE=E:\python\pythonw.exe"
if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"

if defined PYEXE (
    start "" "%PYEXE%" "%~dp0autoclicker.py"
    goto :eof
)

echo pythonw.exe not found, falling back to console mode...
python "%~dp0autoclicker.py"
if errorlevel 1 pause
endlocal
