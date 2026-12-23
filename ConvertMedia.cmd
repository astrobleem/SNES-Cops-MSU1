@echo off
setlocal DisableDelayedExpansion
set "COPS_SOURCE=%~f1"
if not defined COPS_SOURCE if exist "%~dp0VID00001.zip.001" set "COPS_SOURCE=%~dp0VID00001.zip.001"
if not defined COPS_SOURCE if exist "%~dp0VID00001.MP4" set "COPS_SOURCE=%~dp0VID00001.MP4"
if not defined COPS_SOURCE if exist "%~dp0COPS-restored.mp4" set "COPS_SOURCE=%~dp0COPS-restored.mp4"
if not defined COPS_SOURCE (
    echo Drag the .001 or MP4 from your own capture onto ConvertMedia.cmd.
    goto fail
)
if not exist "%~dp0COPS.sfc" (
    echo Download COPS.sfc separately and place it next to this launcher.
    goto fail
)
where wsl.exe >nul 2>nul || goto fail
set "WSLENV=COPS_SOURCE/p:%WSLENV%"
wsl.exe --cd "%~dp0." --exec bash tools/convert_wsl.sh
if errorlevel 1 goto fail
echo Copy distribution to your game folder on the SD card.
pause
exit /b 0
:fail
echo Conversion failed or WSL unavailable. See CONVERTER.md.
pause
exit /b 1
