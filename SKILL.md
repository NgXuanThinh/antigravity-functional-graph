---
name: project-mapper
description: Analyzes project architecture to generate a Mermaid.js diagram. Use this to orient the agent in a new codebase or to update documentation after code changes.
---
# Goals
1. Identify the primary language, scan for function definitions/parameters (including precise start and end line numbers), and produce a visual map.
2. Ensure the scanner script (`scanner.js`, `scanner.py`, `scanner.go`, etc.) and its execution command match the project's technical stack.

# Instructions
1. Detect project language (Python, JS, TS, Go, etc.).
2. If no scanner exists in `.antigravity/`, generate a custom scanner script (e.g., `scanner.js`, `scanner.py`) tailored for this stack that extracts function names, parameters, and precise line ranges (`startLine`, `endLine`).
3. Run the scanner using its native runtime (e.g., `node`, `python`) to produce a JSON structure.
4. Consult `.antigravity/cache.json` for existing descriptions.
5. Generate short "Duties" for new functions.
6. Render/Update the `DIAGRAM.md` Result Artifact with clickable file links that include line range fragments (e.g., `file:///path/to/file.ext#L10-L25`).

# Commands
- /create_function_diagram: Initialize the map and hidden script.
- /update_diagram: Force a full project re-scan.
