#!/bin/bash
set -e

# Portable Local Setup script for Antigravity Function Mapper v2
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ANTIGRAVITY_DIR="./.antigravity"
WORKFLOWS_DIR="./.agents/workflows"
RULES_DIR="./.agents/rules"

echo "Setting up Antigravity Function Mapper v2 in $(pwd)..."

mkdir -p "$ANTIGRAVITY_DIR" "$WORKFLOWS_DIR" "$RULES_DIR"

# Copy Rules
cp "$SOURCE_DIR/GEMINI.md" "$RULES_DIR/GEMINI.md"

# Copy Workflows
cp "$SOURCE_DIR/.agents/workflows/create_function_diagram.md" "$WORKFLOWS_DIR/create_function_diagram.md"
cp "$SOURCE_DIR/.agents/workflows/update_diagram.md" "$WORKFLOWS_DIR/update_diagram.md"

# Copy Pre-Packaged Zero-Dependency Mapper Engines
cp "$SOURCE_DIR/engine/mapper.py" "$ANTIGRAVITY_DIR/mapper.py"
cp "$SOURCE_DIR/engine/mapper.js" "$ANTIGRAVITY_DIR/mapper.js"
chmod +x "$ANTIGRAVITY_DIR/mapper.py" "$ANTIGRAVITY_DIR/mapper.js"

echo ""
echo "Local setup complete (v2)!"
echo "  Rules     : $RULES_DIR/GEMINI.md"
echo "  Workflows : $WORKFLOWS_DIR/"
echo "  Engines   : $ANTIGRAVITY_DIR/mapper.py, mapper.js"
echo ""
echo "Tip: Add '.antigravity/scan_result.json' and '.antigravity/need_duty.json' to your .gitignore."
