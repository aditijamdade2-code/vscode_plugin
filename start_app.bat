@echo off
echo ========================================================
echo        AreneSha AI Labs - YOLOv8 Vision Platform
echo ========================================================
echo.
echo Checking and freeing Port 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
    taskkill /F /PID %%a >nul 2>&1
)
timeout /t 1 /nobreak >nul
echo Launching Vision Platform on http://127.0.0.1:8000 ...
cd backend
python app.py
pause
