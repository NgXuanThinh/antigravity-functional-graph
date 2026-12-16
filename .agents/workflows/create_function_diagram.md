---
description: Analyzes project architecture using zero-token AST scanning, batch file reading, and deterministic 1-tier/2-tier Markdown rendering.
---
# Goals
Generate a high-signal architectural map (`DIAGRAM.md` + optional `.antigravity/maps/*.md`) with rich plain-English Duty descriptions for APIs, classes, and public/complex functions while minimizing LLM token & quota usage.

# Instructions

## Step 0 — Ask User Permission
**Before doing anything else**, ask the user:
> "I will scan the project source files and generate `DIAGRAM.md`. This will read your source code. Do you want to proceed?"
Stop here if the user declines.

## Step 1 — Select Pre-Packaged Engine & Execution Environment
1. Detect the project's primary runtime:
   - Python or Polyglot (Python + JS/TS, e.g., FastAPI + Chrome Extension): use `.antigravity/mapper.py`.
   - Node.js / TypeScript: use `.antigravity/mapper.js`.
   - Other stacks (Go/Rust/Java/C#): fallback to generating a native scanner outputting the same v2 `scan_result.json` schema.
2. Check `.antigravity/cache.json` for `"scannerEnv"`. If missing, ask the user whether to run locally or inside a Docker container (per `GEMINI.md`).

## Step 2 — Zero-Token AST Scan & Delta Plan
Run the deterministic engine to scan source files and build the minimal LLM worklist (0 LLM tokens):
- Python (local):
  ```bash
  python .antigravity/mapper.py scan --root .
  python .antigravity/mapper.py diff --root .
  ```
- Python (Docker with multi-root, e.g. `/app` + `/extension`):
  ```bash
  docker exec <container> python /app/.antigravity/mapper.py scan --root /app --extra-root /extension:extension --extra-root /shared:shared --host-root <host_workspace_path>
  docker exec <container> python /app/.antigravity/mapper.py diff --root /app
  ```
- Node.js (local):
  ```bash
  node .antigravity/mapper.js scan --root .
  node .antigravity/mapper.js diff --root .
  ```
*(Optional: pass `--trust-docstrings true` if the user wants to reuse existing docstrings >= 25 chars to save ~25% more tokens.)*

## Step 3 — Batch-Read Files & Write Compact `duty_patch.json` (Only LLM Step)
1. Read `.antigravity/need_duty.json`. If `needLLMSymbols == 0` and `needLLMModules == 0`, skip directly to Step 4.
2. **Batch by FILE (NEVER read 1 function per tool call)**:
   - Read the files listed in `needFiles` in parallel batches (e.g., 5–7 files per turn).
   - Reading full files gives you class/import/route context and cuts tool-call & thinking overhead by >70%.
3. Write **ONLY** `.antigravity/duty_patch.json` with concise, specific 1–2 sentence descriptions (no generic labels like "Core/Helper Logic" or "Executes module-specific logic"):
   ```json
   {
     "modules": {
       "backend/orchestrator": "Coordinates the ReAct loop, LLM provider factory, SSE stream parsing, and Reverse RPC bridge."
     },
     "symbols": {
       "backend/main.py::chat_endpoint": "POST /api/chat — Streams SSE agent responses for user queries with 800ms duplicate-submission debouncing."
     }
   }
   ```

## Step 4 — Zero-Token Deterministic Render
Run the renderer to merge `duty_patch.json` into `.antigravity/cache.json` and automatically generate either:
- **1-Tier `DIAGRAM.md`** (small repos: <= 15 files and <= 80 symbols), OR
- **2-Tier Static Markdown** (`DIAGRAM.md` Architecture Index < 150 lines + `.antigravity/maps/<module>.md` per module).

```bash
python .antigravity/mapper.py render --root .
# or: node .antigravity/mapper.js render --root .
```
*(In Docker, pass `--host-root <host_workspace_path>` so clickable IDE links resolve on the host.)*

Do NOT manually write or reformat `DIAGRAM.md` or `cache.json` via LLM output — the renderer handles all formatting, Mermaid diagrams, `inDegree` shared hubs, and line links deterministically.
