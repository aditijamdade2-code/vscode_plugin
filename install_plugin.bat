@echo off
echo ========================================================
echo        Installing Lyra AI Platform into VS Code
echo ========================================================
echo.
if exist "lyra-ai-1.5.4.vsix" (
    call code --install-extension lyra-ai-1.5.4.vsix --force
) else if exist "extension\lyra-ai-1.5.4.vsix" (
    call code --install-extension extension\lyra-ai-1.5.4.vsix --force
) else if exist "lyra-ai-1.5.3.vsix" (
    call code --install-extension lyra-ai-1.5.3.vsix --force
) else if exist "extension\lyra-ai-1.5.3.vsix" (
    call code --install-extension extension\lyra-ai-1.5.3.vsix --force
) else if exist "lyra-ai-1.5.2.vsix" (
    call code --install-extension lyra-ai-1.5.2.vsix --force
) else if exist "extension\lyra-ai-1.5.2.vsix" (
    call code --install-extension extension\lyra-ai-1.5.2.vsix --force
) else if exist "lyra-ai-1.5.1.vsix" (
    call code --install-extension lyra-ai-1.5.1.vsix --force
) else if exist "extension\lyra-ai-1.5.1.vsix" (
    call code --install-extension extension\lyra-ai-1.5.1.vsix --force
) else if exist "lyra-ai-1.4.9.vsix" (
    call code --install-extension lyra-ai-1.4.9.vsix --force
) else if exist "extension\lyra-ai-1.4.9.vsix" (
    call code --install-extension extension\lyra-ai-1.4.9.vsix --force
) else if exist "lyra-ai-1.4.8.vsix" (
    call code --install-extension lyra-ai-1.4.8.vsix --force
) else if exist "extension\lyra-ai-1.4.8.vsix" (
    call code --install-extension extension\lyra-ai-1.4.8.vsix --force
) else if exist "lyra-ai-1.4.7.vsix" (
    call code --install-extension lyra-ai-1.4.7.vsix --force
) else if exist "extension\lyra-ai-1.4.7.vsix" (
    call code --install-extension extension\lyra-ai-1.4.7.vsix --force
) else if exist "lyra-ai-1.1.0.vsix" (
    call code --install-extension lyra-ai-1.1.0.vsix --force
) else if exist "lyra-ai-1.0.0.vsix" (
    call code --install-extension lyra-ai-1.0.0.vsix --force
) else (
    for %%f in (lyra-ai-*.vsix extension\lyra-ai-*.vsix) do (
        call code --install-extension "%%f" --force
        goto :done
    )
)
:done
echo.
echo ========================================================
echo Installation complete! 
echo Reload VS Code (Ctrl+Shift+P -^> Developer: Reload Window)
echo ========================================================
pause
