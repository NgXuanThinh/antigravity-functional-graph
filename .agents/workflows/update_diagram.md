---
description: Incrementally re-scan changed source files via bodyHash and deterministically update DIAGRAM.md with minimal LLM tokens.
---
# Goals
Keep `DIAGRAM.md` (and `.antigravity/maps/*.md`) 100% synchronized with source code while spending **0 LLM tokens** on unchanged or line-shifted functions, and only generating Duty descriptions for genuinely new or body-modified APIs/classes/functions.

# Instructions

## Step 0 — Ask User Permission
**Before doing anything**, ask the user:
> "I will re-scan your source files and incrementally update `DIAGRAM.md`. Do you want to proceed?"
Stop here if the user declines.

## Step 1 — Run Zero-Token Scan & `bodyHash` Diff
1. Locate `.antigravity/mapper.py` or `.antigravity/mapper.js` (and reuse `"scannerEnv"` from `.antigravity/cache.json`).
   - **Fallback**: If the engine or `cache.json` is missing, run `/create_function_diagram` instead.
2. Execute `scan` and `diff` using the saved native/Docker runtime:
   ```bash
   python .antigravity/mapper.py scan --root .
   python .antigravity/mapper.py diff --root .
   ```
   *(Or `node .antigravity/mapper.js scan --root .` followed by `diff`.)*
3. Inspect stdout from `diff`:
   - Functions whose **line numbers shifted** but whose `bodyHash` is unchanged are handled automatically with **0 LLM tokens**.
   - If stdout contains `NO_LLM_NEEDED`:
     - If `auto_shifted > 0` or `deleted > 0`, jump directly to **Step 3 (Render)** to refresh line links with **0 LLM tokens**.
     - Otherwise, print `"No source code changes detected. DIAGRAM.md is already up to date."` and stop.

## Step 2 — Write Minimal `duty_patch.json` (Only Changed/New Symbols)
1. Read `.antigravity/need_duty.json`.
2. Read **only** the files listed in `needFiles` (in parallel if > 1 file).
3. Write `.antigravity/duty_patch.json` containing **only** the newly added or body-modified `modules` and `symbols` entries:
   ```json
   {
     "modules": {},
     "symbols": {
       "backend/tools/search_tool.py::search_web": "Executes web queries via LangSearch or DuckDuckGo with ad filtering, domain anchoring, and brand-entity reranking."
     }
   }
   ```
   - Every duty must be 1–2 specific sentences explaining purpose, inputs/outputs, and notable side-effects/edge cases.
   - Generic labels ("Core/Helper Logic", "Executes module-specific logic") are forbidden.

## Step 3 — Zero-Token Deterministic Render & Cache Sync
Run the renderer to merge `duty_patch.json` into `.antigravity/cache.json`, remove deleted entries, update all shifted `#Lstart-Lend` links, and regenerate `DIAGRAM.md` (and `.antigravity/maps/*.md` in 2-tier mode):
```bash
python .antigravity/mapper.py render --root .
# or: node .antigravity/mapper.js render --root .
```
Confirm concisely to the user which symbols/modules were updated and how many line links were auto-shifted at zero LLM cost.
