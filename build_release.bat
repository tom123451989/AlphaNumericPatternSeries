@echo off
setlocal
cd /d "%~dp0"
python build_release.py
if errorlevel 1 (
    echo.
    echo Release build failed with error %errorlevel%.
    exit /b %errorlevel%
)
echo.
echo Standalone installer ready inside release\AlphaNumericPatternSeries_Setup.exe
endlocal
