@echo off
setlocal

for %%I in ("%~dp0.") do set "APP_ROOT=%%~fI"
set "LAUNCH_SCRIPT=%APP_ROOT%\shells\launch.ps1"

if not exist "%LAUNCH_SCRIPT%" (
    powershell.exe -NoLogo -NoProfile -Command ^
      "Write-Host ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('W+OCqOODqeODvF0g6LW35YuV44K544Kv44Oq44OX44OI44GM6KaL44Gk44GL44KK44G+44Gb44KT44CC44Ki44OX44Oq44Kx44O844K344On44Oz5LiA5byP44KS5YaN5Y+W5b6X44GX44Gm44GP44Gg44GV44GE44CC'))) -ForegroundColor Red"
    pause
    exit /b 1
)

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%LAUNCH_SCRIPT%" -ApplicationRoot "%APP_ROOT%"
set "LAUNCH_EXIT=%ERRORLEVEL%"
if not "%LAUNCH_EXIT%"=="0" pause
exit /b %LAUNCH_EXIT%
