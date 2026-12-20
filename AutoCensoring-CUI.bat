@echo off
setlocal EnableExtensions DisableDelayedExpansion
if "%~1"=="" goto usage
if not [%2]==[] goto usage
set "python=%~dp0.venv\Scripts\python.exe"
if not exist "%python%" (
    echo Python runtime not found. Run setup.bat first. 1>&2
    exit /b 3
)

rem A final backslash would escape the closing quote in Python's argv.
set "target=%~1"
if "%target:~-1%"=="\" set "target=%target%."
"%python%" -E -s -u "%~dp0cli.py" "%target%"
exit /b %errorlevel%

:usage
echo Usage: AutoCensoring-CUI.bat "absolute path to one image or directory" 1>&2
exit /b 2
