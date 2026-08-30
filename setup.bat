@echo off
setlocal

for %%I in ("%~dp0.") do set "APP_ROOT=%%~fI"
set "BOOTSTRAP_DIR=%APP_ROOT%\shells"
set "BOOTSTRAP=%BOOTSTRAP_DIR%\bootstrap.ps1"
set "BOOTSTRAP_COMMON=%BOOTSTRAP_DIR%\common.ps1"
set "BOOTSTRAP_GIT=%BOOTSTRAP_DIR%\git\install_git.ps1"
set "AUTOCENSORING_BOOTSTRAP_DIR=%BOOTSTRAP_DIR%"
set "KEEP_SETUP=0"
if exist "%APP_ROOT%\.git" set "KEEP_SETUP=1"

set "NEED_BOOTSTRAP=0"
if "%KEEP_SETUP%"=="0" set "NEED_BOOTSTRAP=1"
if not exist "%BOOTSTRAP%" set "NEED_BOOTSTRAP=1"
if not exist "%BOOTSTRAP_COMMON%" set "NEED_BOOTSTRAP=1"
if not exist "%BOOTSTRAP_GIT%" set "NEED_BOOTSTRAP=1"
if not exist "%APP_ROOT%\.venv\Scripts\python.exe" set "NEED_BOOTSTRAP=1"

if "%NEED_BOOTSTRAP%"=="1" (
    if not exist "%BOOTSTRAP_DIR%\git" mkdir "%BOOTSTRAP_DIR%\git"
    powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ^
      "$base = 'https://raw.githubusercontent.com/Sunao-Yoshii/AutoCensoring/main/shells';" ^
      "$root = $env:AUTOCENSORING_BOOTSTRAP_DIR;" ^
      "$files = @(" ^
      "  'bootstrap.ps1', 'common.ps1', 'InstallAutoCensoring.ps1', 'launch.ps1'," ^
      "  'git/install_git.ps1', 'python/install_python.ps1', 'python/make_venv.ps1'" ^
      ");" ^
      "foreach ($file in $files) {" ^
      "  $destination = Join-Path $root ($file.Replace('/', '\'));" ^
      "  $parent = Split-Path -Parent $destination;" ^
      "  New-Item -ItemType Directory -Path $parent -Force | Out-Null;" ^
      "  Invoke-WebRequest -Uri ($base + '/' + $file) -OutFile $destination -UseBasicParsing;" ^
      "}"
    if errorlevel 1 (
        pause
        exit /b 1
    )
)

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%BOOTSTRAP%" -ApplicationRoot "%APP_ROOT%"
set "SETUP_EXIT=%ERRORLEVEL%"

if not "%SETUP_EXIT%"=="0" (
    pause
    exit /b %SETUP_EXIT%
)

if "%KEEP_SETUP%"=="1" (
    pause
    exit /b 0
)

pause
del /f /q "%~f0" >nul 2>&1
