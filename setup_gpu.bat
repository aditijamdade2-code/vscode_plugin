@echo off
setlocal enabledelayedexpansion

echo ========================================================================
echo     ARENESHA AI LABS -- LYRA GPU PLATFORM SETUP (Windows / NVIDIA CUDA)
echo ========================================================================
echo.

:: 1. Check NVIDIA Driver & GPU
echo [1/5] Checking NVIDIA GPU hardware...
where nvidia-smi >nul 2>nul
if %ERRORLEVEL% equ 0 (
    echo [OK] NVIDIA Driver detected:
    nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
    echo.
) else (
    echo [WARNING] nvidia-smi was not found!
    echo Please ensure NVIDIA GeForce or Studio drivers are installed:
    echo https://www.nvidia.com/Download/index.aspx
    echo.
)

:: 2. Check Python
echo [2/5] Checking Python...
python --version >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.10 or 3.11 from python.org.
    pause
    exit /b 1
)
python --version

:: 3. Setup Virtual Environment
echo [3/5] Setting up Python virtual environment...
if not exist "venv" (
    python -m venv venv
)
call venv\Scripts\activate.bat
python -m pip install --upgrade pip setuptools wheel -q

:: 4. Install CUDA PyTorch & Dependencies
echo [4/5] Installing PyTorch with CUDA 12.4 acceleration...
pip install -r backend\requirements-gpu.txt

:: 5. Verify CUDA Acceleration
echo [5/5] Verifying PyTorch CUDA acceleration...
python -c "import torch; print('PyTorch Version:', torch.__version__); print('CUDA Available :', torch.cuda.is_available()); print('Device Name    :', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU Fallback')"

echo.
echo ========================================================================
echo [OK] Setup Complete! Lyra GPU Platform is ready.
echo To start the engine:
echo   python backend\app.py
echo ========================================================================
echo.
pause
