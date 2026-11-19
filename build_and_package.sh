#!/usr/bin/env bash
# ========================================================
#    Building and Packaging Lyra AI Platform (macOS & Linux)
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
echo "        Building and Packaging Lyra AI Platform         "
echo "========================================================"
echo ""

cd "$ROOT_DIR/extension"

if ! command -v npm >/dev/null 2>&1; then
  echo "[ERROR] Node.js / npm not found. Please install Node.js."
  exit 1
fi

echo "Compiling TypeScript..."
npm run compile

echo "Packaging VS Code Extension (.vsix)..."
npx @vscode/vsce package --no-dependencies --allow-missing-repository

echo ""
echo "Copying package to project root..."
cp -f lyra-ai-1.1.0.vsix "$ROOT_DIR/lyra-ai-1.1.0.vsix" 2>/dev/null || cp -f *.vsix "$ROOT_DIR/"

echo "========================================================"
echo "Package created successfully: lyra-ai-1.1.0.vsix"
echo "========================================================"
