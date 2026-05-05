@echo off
REM PyInstaller one-shot build for Windows.
REM Produces dist\windows-<arch>\scan_iphone_media.exe (single file, no deps).

setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul

where python >nul 2>&1
if errorlevel 1 (
    echo [error] python not found on PATH.
    echo Install Python 3.10+ from https://www.python.org/downloads/windows/ then re-run.
    exit /b 1
)

for /f "tokens=2 delims==" %%a in ('wmic os get osarchitecture /value 2^>nul ^| find "="') do set OSARCH=%%a
if "%OSARCH%"=="" set OSARCH=%PROCESSOR_ARCHITECTURE%
set OSARCH=%OSARCH: =%

set OUTDIR=dist\windows-%OSARCH%

echo [build] target=%OUTDIR%
echo [build] installing build deps (PyInstaller, Pillow, hachoir) ...
python -m pip install --upgrade pip >nul
python -m pip install --quiet pyinstaller Pillow hachoir
if errorlevel 1 (
    echo [error] pip install failed.
    exit /b 1
)

if exist build rmdir /s /q build
if exist "%OUTDIR%" rmdir /s /q "%OUTDIR%"

echo [build] running PyInstaller ...
python -m PyInstaller ^
    --onefile ^
    --name scan_iphone_media ^
    --distpath "%OUTDIR%" ^
    --workpath build ^
    --specpath build ^
    --clean ^
    --noconfirm ^
    scan_iphone_media.py

if errorlevel 1 (
    echo [error] PyInstaller failed.
    exit /b 1
)

echo.
echo [done] binary = %OUTDIR%\scan_iphone_media.exe
dir "%OUTDIR%\scan_iphone_media.exe"
endlocal
