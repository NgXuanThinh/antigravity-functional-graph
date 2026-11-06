# Antigravity Function Mapper Setup (Portable Local Setup)

You can now run this setup tool from **any** project on your machine without copying these files into the project first.

## How to Install Locally (Portable)

**For Windows Users:**
1. Open a terminal (CMD or PowerShell) in the project you want to map.
2. Run this script by its absolute path:
   ```cmd
   D:\WorkSpace\extension_app\antigravity_function_mapper\setup.bat
   ```
   *This hides configuration files cleanly away into `.antigravity/` and `.agents/` (for workflows and rules).*

**For Mac / Linux / WSL Users:**
1. Run the script by its path:
   ```bash
   /path/to/setup.sh
   ```

## Why this works?
The script is now "smart"—it knows where its source files (`SKILL.md`, `GEMINI.md`) are located relative to itself, but it always installs the `.antigravity` folder into your **Current Working Directory**.
