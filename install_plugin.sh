#!/usr/bin/env bash
# ========================================================
#    Installing Lyra AI Platform into VS Code (macOS & Linux)
# ========================================================

set -e

SOURCE="${BASH_SOURCE[0]}"
while [ -h "$SOURCE" ]; do
  DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"
  SOURCE="$(readlink "$SOURCE")"
  [[ $SOURCE != /* ]] && SOURCE="$DIR/$SOURCE"
done
ROOT_DIR="$( cd -P "$( dirname "$SOURCE" )" >/dev/null 2>&1 && pwd )"

echo "========================================================"
echo "        Installing Lyra AI Platform into VS Code        "
echo "========================================================"
echo ""

# Find VS Code CLI
CODE_CMD=""
if command -v code >/dev/null 2>&1; then
  CODE_CMD="code"
elif [ -f "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code" ]; then
  CODE_CMD="/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
elif [ -f "$HOME/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code" ]; then
  CODE_CMD="$HOME/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
else
  echo "[WARNING] 'code' command line tool was not found in PATH."
  echo "On macOS: Open VS Code -> Press Cmd+Shift+P -> Type 'Shell Command: Install code command in PATH'."
  echo "Or install the extension manually inside VS Code: Extensions panel -> ... -> Install from VSIX."
  exit 1
fi

cd "$ROOT_DIR"
VSIX_FILE=""
if [ -f "lyra-ai-1.5.4.vsix" ]; then
  VSIX_FILE="lyra-ai-1.5.4.vsix"
elif [ -f "extension/lyra-ai-1.5.4.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.5.4.vsix"
elif [ -f "lyra-ai-1.5.3.vsix" ]; then
  VSIX_FILE="lyra-ai-1.5.3.vsix"
elif [ -f "extension/lyra-ai-1.5.3.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.5.3.vsix"
elif [ -f "lyra-ai-1.5.2.vsix" ]; then
  VSIX_FILE="lyra-ai-1.5.2.vsix"
elif [ -f "extension/lyra-ai-1.5.2.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.5.2.vsix"
elif [ -f "lyra-ai-1.5.1.vsix" ]; then
  VSIX_FILE="lyra-ai-1.5.1.vsix"
elif [ -f "extension/lyra-ai-1.5.1.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.5.1.vsix"
elif [ -f "lyra-ai-1.4.9.vsix" ]; then
  VSIX_FILE="lyra-ai-1.4.9.vsix"
elif [ -f "extension/lyra-ai-1.4.9.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.4.9.vsix"
elif [ -f "lyra-ai-1.4.8.vsix" ]; then
  VSIX_FILE="lyra-ai-1.4.8.vsix"
elif [ -f "extension/lyra-ai-1.4.8.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.4.8.vsix"
elif [ -f "lyra-ai-1.4.7.vsix" ]; then
  VSIX_FILE="lyra-ai-1.4.7.vsix"
elif [ -f "extension/lyra-ai-1.4.7.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.4.7.vsix"
elif [ -f "lyra-ai-1.1.0.vsix" ]; then
  VSIX_FILE="lyra-ai-1.1.0.vsix"
elif [ -f "extension/lyra-ai-1.1.0.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.1.0.vsix"
elif [ -f "lyra-ai-1.0.0.vsix" ]; then
  VSIX_FILE="lyra-ai-1.0.0.vsix"
elif [ -f "extension/lyra-ai-1.0.0.vsix" ]; then
  VSIX_FILE="extension/lyra-ai-1.0.0.vsix"
fi

if [ -z "$VSIX_FILE" ]; then
  echo "[ERROR] No .vsix file found in $ROOT_DIR. Please build with ./build_and_package.sh first."
  exit 1
fi

echo "Installing $VSIX_FILE into VS Code..."
"$CODE_CMD" --install-extension "$VSIX_FILE" --force

echo ""
echo "========================================================"
echo "Installation complete!"
echo "Reload VS Code (Cmd+Shift+P on Mac / Ctrl+Shift+P on Linux -> Developer: Reload Window)"
echo "========================================================"
