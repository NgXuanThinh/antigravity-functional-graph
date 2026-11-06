#!/bin/bash

# Portable Local Setup script for Antigravity Codebase Mapper
# This script installs the SKILL.md, GEMINI.md, and Workflows locally.

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ANTIGRAVITY_DIR="./.antigravity"
WORKFLOWS_DIR="./.agents/workflows"
RULES_DIR="./.agents/rules"
ANTIGRAVITY_DIR="./.antigravity"
WORKFLOWS_DIR="./.agents/workflows"
RULES_DIR="./.agents/rules"

echo "Setting up local Antigravity configuration in $(pwd)..."

# Create directories
mkdir -p "$ANTIGRAVITY_DIR"
mkdir -p "$WORKFLOWS_DIR"
mkdir -p "$RULES_DIR"

# Copy files
cp "$SOURCE_DIR/GEMINI.md" "$RULES_DIR/GEMINI.md"
cp "$SOURCE_DIR/.agents/workflows/create_function_diagram.md" "$WORKFLOWS_DIR/create_function_diagram.md"
cp "$SOURCE_DIR/.agents/workflows/update_diagram.md" "$WORKFLOWS_DIR/update_diagram.md"

echo ""
echo "Local setup complete!"
echo "Configuration created in: $ANTIGRAVITY_DIR and .agents/ (rules, workflows)"
