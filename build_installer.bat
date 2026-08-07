@echo off
setlocal EnableDelayedExpansion
title A.P.E.X. — Full Installer Build Pipeline
cd /d "%~dp0"

echo.
echo  ╔══════════════════════════════════════════════════════════╗
echo  ║      A.P.E.X. — Windows Installer Build Pipeline        ║
echo  ║      Step 1: PyInstaller   Step 2: Inno Setup           ║
echo  ╚══════════════════════════════════════════════════════════╝
echo.

:: ── STEP 1: Check virtual environment ────────────────────────────
if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] .venv not found. Run this from your project root.
    pause & exit /b 1
)
call .venv\Scripts\activate.bat

:: ── STEP 2: Install PyInstaller ──────────────────────────────────
echo [1/5] Installing build tools...
pip install pyinstaller pyinstaller-hooks-contrib pillow --quiet
if errorlevel 1 ( echo [ERROR] pip install failed & pause & exit /b 1 )

:: ── STEP 3: Convert icon ─────────────────────────────────────────
echo [2/5] Preparing icon...
python make_ico.py

:: ── STEP 4: PyInstaller build ────────────────────────────────────
echo.
echo [3/5] Building application with PyInstaller...
echo       (This takes 5-10 minutes — please wait)
echo.
pyinstaller APEX.spec --noconfirm --clean
if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller build failed. Check output above.
    pause & exit /b 1
)
echo.
echo  PyInstaller build COMPLETE.

:: ── STEP 5: Find Inno Setup ──────────────────────────────────────
echo.
echo [4/5] Locating Inno Setup compiler...

set "ISCC="
:: Common install locations
for %%P in (
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    "C:\Program Files\Inno Setup 6\ISCC.exe"
    "C:\Program Files (x86)\Inno Setup 5\ISCC.exe"
    "C:\Program Files\Inno Setup 5\ISCC.exe"
) do (
    if exist %%P (
        set "ISCC=%%~P"
        goto :found_iscc
    )
)

:: Not found — download and install silently
echo  Inno Setup not found. Downloading installer...
powershell -Command ^
  "Invoke-WebRequest -Uri 'https://jrsoftware.org/download.php/is.exe' -OutFile 'inno_setup_installer.exe'"
if errorlevel 1 (
    echo [ERROR] Could not download Inno Setup.
    echo  Please download it manually from: https://jrsoftware.org/isdl.php
    echo  Then re-run this script.
    pause & exit /b 1
)
echo  Installing Inno Setup silently...
start /wait inno_setup_installer.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
del /f /q inno_setup_installer.exe

:: Try again after install
for %%P in (
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    "C:\Program Files\Inno Setup 6\ISCC.exe"
) do (
    if exist %%P (
        set "ISCC=%%~P"
        goto :found_iscc
    )
)

echo [ERROR] Could not locate ISCC.exe even after install.
pause & exit /b 1

:found_iscc
echo  Found: !ISCC!

:: ── STEP 6: Compile Inno Setup installer ─────────────────────────
echo.
echo [5/5] Compiling Windows Installer (APEX_Setup.exe)...
"!ISCC!" "APEX_Installer.iss"
if errorlevel 1 (
    echo.
    echo [ERROR] Inno Setup compilation failed.
    pause & exit /b 1
)

:: ── DONE ─────────────────────────────────────────────────────────
echo.
echo  ╔══════════════════════════════════════════════════════════╗
echo  ║   ✅  BUILD COMPLETE!                                    ║
echo  ╠══════════════════════════════════════════════════════════╣
echo  ║                                                          ║
echo  ║   Installer file:                                        ║
echo  ║   %~dp0APEX_Setup.exe
echo  ║                                                          ║
echo  ║   Share this single file with anyone!                   ║
echo  ║   They double-click it to install A.P.E.X.              ║
echo  ║   like any normal Windows application.                  ║
echo  ║                                                          ║
echo  ╚══════════════════════════════════════════════════════════╝
echo.
pause
