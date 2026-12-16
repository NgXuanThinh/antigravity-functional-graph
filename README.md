# Antigravity Function Mapper v2 (Portable Local Setup)

Zero-DB, local-first codebase mapper for AI coding agents featuring **zero-token AST scanning**, **`bodyHash` incremental updates**, **batch file reading**, and **deterministic 1-Tier / 2-Tier Static Markdown rendering**.

## What's New in v2
- **Pre-Packaged Zero-Dependency Engines (`engine/mapper.py` & `engine/mapper.js`)**: Python stdlib `ast`, TypeScript Compiler API (when available) / JS state-machine parser, and Go scanner — captures classes, methods, HTTP routes, TypeScript types, docstrings, call lists, and `bodyHash` at **0 LLM tokens**.
- **Zero-Token Deterministic Renderer**: LLM only writes concise business-intent Duties into `.antigravity/duty_patch.json`; the script merges `cache.json` and renders `DIAGRAM.md` + Mermaid diagrams automatically.
- **2-Tier Static Markdown**: Small repos get 1 `DIAGRAM.md`; medium/large repos (>15 files or >80 symbols) automatically get a compact Tier-1 `DIAGRAM.md` Architecture Index (<150 lines) linking to per-module Tier-2 maps in `.antigravity/maps/*.md` — **0 background RAM/CPU, no MCP server required**.
- **Smart Rules (`GEMINI.md`)**: Context-aware reading (allows reading full small files <200 lines and headers/imports for large files) + automatic stale-line recovery.

## How to Install Locally (Portable)

**For Windows Users:**
1. Open a terminal (CMD or PowerShell) in the project you want to map.
2. Run:
   ```cmd
   D:\WorkSpace\extension_app\antigravity_function_mapper\setup.bat
   ```
   *Installs rules into `.agents/rules/`, workflows into `.agents/workflows/`, and pre-packaged engines into `.antigravity/`.*

**For Mac / Linux / WSL Users:**
```bash
/path/to/antigravity_function_mapper/setup.sh
```

## Documentation & Benchmarks
- Architecture design & real-world token/cost benchmarks (`Gemini 4 Hydrogen — Medium`): [IMPROVEMENT_PROPOSAL.md](IMPROVEMENT_PROPOSAL.md)
- Step-by-step Create & Update performance testing guide: [PERFORMANCE_TESTING.md](PERFORMANCE_TESTING.md)
