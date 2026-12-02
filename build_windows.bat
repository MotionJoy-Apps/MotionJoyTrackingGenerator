@echo off
rem Build the Windows onedir app and zip it for a GitHub Release.
setlocal
cd /d "%~dp0"

if not exist .build_venv (
    python -m venv .build_venv || goto :error
)
call .build_venv\Scripts\activate.bat || goto :error

python -m pip install --upgrade pip
python -m pip install psutil pyinstaller pillow || goto :error

pyinstaller MotionJoyTrackingGenerator.spec --noconfirm || goto :error

set ZIP=MotionJoyTrackingGenerator-v1.0.0-win64.zip
if exist %ZIP% del %ZIP%
powershell -NoProfile -Command "Compress-Archive -Path 'dist\MotionJoyTrackingGenerator' -DestinationPath '%ZIP%'" || goto :error

echo.
echo Built dist\MotionJoyTrackingGenerator and %ZIP%
exit /b 0

:error
echo Build failed.
exit /b 1
