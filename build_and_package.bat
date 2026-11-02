@echo off
echo ========================================================
echo        Building and Packaging Lyra AI Platform
echo ========================================================
echo.
cd extension
call npx @vscode/vsce package --no-dependencies --allow-missing-repository
echo.
echo Package created: extension\lyra-ai-1.1.0.vsix
copy /y lyra-ai-1.1.0.vsix ..\lyra-ai-1.1.0.vsix
echo ========================================================
pause
