@echo off
title A.P.E.X. — Build EXE
cd /d "%~dp0"
echo ============================================================
echo  A.P.E.X. — Build to Executable
echo ============================================================
echo.

:: Activate virtual environment
echo [1/4] Activating virtual environment...
call .venv\Scripts\activate.bat
if errorlevel 1 (
    echo ERROR: Could not activate .venv. Make sure it exists.
    pause
    exit /b 1
)

:: Install PyInstaller if not present
echo.
echo [2/4] Installing / verifying PyInstaller...
:: To permanently eliminate Windows Defender false-positive flags, run:
:: pip install --no-binary :all: pyinstaller
pip install pyinstaller --quiet
if errorlevel 1 (
    echo ERROR: Failed to install PyInstaller.
    pause
    exit /b 1
)

:: Install pyinstaller hooks for extra packages
pip install pyinstaller-hooks-contrib --quiet

:: Convert icon.png to icon.ico for Windows taskbar/Start Menu
echo.
echo [3/4] Converting icon...
python -c "
try:
    from PIL import Image
    img = Image.open('icon.png')
    img.save('icon.ico', format='ICO', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])
    print('  icon.ico created successfully.')
except Exception as e:
    print(f'  Could not create .ico (Pillow may not be installed): {e}')
    print('  Using icon.png directly - this is fine.')
"

:: Run PyInstaller
echo.
echo [4/4] Running PyInstaller (this may take 5-10 minutes)...
echo       Please wait...
echo.
pyinstaller APEX.spec --noconfirm --clean

if errorlevel 1 (
    echo.
    echo ============================================================
    echo  BUILD FAILED. See errors above.
    echo ============================================================
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  BUILD COMPLETE!
echo ============================================================
echo.
echo  Your app is ready at:
echo  %~dp0dist\APEX\APEX.exe
echo.
echo  To distribute: ZIP the entire "dist\APEX" folder and
echo  share it. The user runs APEX.exe inside that folder.
echo.
pause
