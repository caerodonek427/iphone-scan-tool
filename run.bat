@echo off
REM Path-B one-shot runner for Windows.
REM Detects Python, installs Pillow+hachoir if missing, runs the scanner.
REM Forwards all CLI args to scan_iphone_media.py.

setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul

set "CALLER_CWD=%CD%"
set "TOOL_DIR=%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [error] python not found on PATH.
    echo.
    echo Install Python first, then re-run this script:
    echo   Option 1: winget install Python.Python.3.12
    echo   Option 2: https://www.python.org/downloads/windows/
    echo            ^(tick "Add python.exe to PATH" during install^)
    echo.
    pause
    exit /b 1
)

python -c "import PIL, hachoir" >nul 2>&1
if errorlevel 1 (
    echo [setup] installing Pillow and hachoir ^(first run only^) ...
    python -m pip install --upgrade pip >nul
    python -m pip install --quiet Pillow hachoir
    if errorlevel 1 (
        echo [error] pip install failed. Check your network or proxy settings.
        pause
        exit /b 1
    )
)

if "%~1"=="" (
    echo [run] no args given, scanning 2018-04 default window on all fixed drives.
    echo       Tip: pass --year-month YYYY-MM and --include-hidden as needed.
    echo.
)

REM Keep caller's cwd so reports land there, but reference the script by absolute path
python "%TOOL_DIR%scan_iphone_media.py" %*
set RC=%ERRORLEVEL%

echo.
echo [done] reports written to: %CALLER_CWD%
pause
exit /b %RC%
