@echo off
echo ========================================================
echo        Installing Lyra AI Platform into VS Code
echo ========================================================
echo.
if exist "lyra-ai-1.1.0.vsix" (
    call code --install-extension lyra-ai-1.1.0.vsix --force
) else if exist "lyra-ai-1.0.0.vsix" (
    call code --install-extension lyra-ai-1.0.0.vsix --force
) else (
    call code --install-extension extension\lyra-ai-1.1.0.vsix --force
)
echo.
echo ========================================================
echo Installation complete! 
echo Reload VS Code (Ctrl+Shift+P -^> Developer: Reload Window)
echo ========================================================
pause
