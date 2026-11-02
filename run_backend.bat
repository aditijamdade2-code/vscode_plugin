@echo off
echo ========================================================
echo        AreneSha AI Labs - Lyra CPU Engine
echo ========================================================
echo.
echo Checking and freeing Port 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
    taskkill /F /PID %%a >nul 2>&1
)
timeout /t 1 /nobreak >nul
cd backend
echo Starting Engine on http://127.0.0.1:8000 ...
python app.py
pause
