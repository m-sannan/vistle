@echo off
title Build Vistle for Windows
echo ===========================================
echo Building Vistle (PyInstaller, Vistle.spec)
echo ===========================================
echo.

python -m pip install --upgrade pyinstaller || goto :error
python -m PyInstaller --noconfirm --clean Vistle.spec || goto :error

if exist "dist\Vistle\Vistle.exe" (
    echo [SUCCESS] dist\Vistle\Vistle.exe
    echo Optional installer: install Inno Setup 6, then run
    echo   "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" /DAppVersion=dev packaging\windows\vistle.iss
) else (
    goto :error
)
pause
exit /b 0

:error
echo [ERROR] Build failed. Please check above logs.
pause
exit /b 1
