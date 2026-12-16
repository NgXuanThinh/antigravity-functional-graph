---
name: project-mapper
description: Analyzes project architecture via zero-token AST scanning, bodyHash delta filtering, and deterministic 1-tier/2-tier Mermaid Markdown rendering. Use this to orient the agent in a new codebase or incrementally update documentation after code changes.
---
# Goals
1. Scan project source code (Python AST, JS/TS AST/state-machine, Go) at zero LLM token cost, extracting classes, HTTP routes, functions, parameters, `bodyHash`, docstrings, calls, and precise line ranges.
2. Spend LLM tokens **only** on writing concise plain-English Duty descriptions for new or body-modified modules, classes, APIs, and public/complex functions (batch-read by file -> `.antigravity/duty_patch.json`).
3. Deterministically render either a 1-tier `DIAGRAM.md` (small repos) or a 2-tier Static Markdown map (`DIAGRAM.md` index < 150 lines + `.antigravity/maps/<module>.md`) at zero LLM output token cost.

# Commands
- `/create_function_diagram`: Run full zero-token AST scan, batch-generate missing Duties into `duty_patch.json`, and deterministically render `DIAGRAM.md` (+ Tier-2 module maps).
- `/update_diagram`: Run incremental `bodyHash` delta scan — auto-shift unchanged line numbers at 0 LLM tokens, describe only truly modified/new symbols, and re-render deterministically.
