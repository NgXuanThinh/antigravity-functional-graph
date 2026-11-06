# 🛸 Implementation: Antigravity Codebase Mapper

## 1. Global Skill Setup (The Mapper Engine)
This skill is stored globally so it is available in every project you open without manual setup.

**Workflow files:**
- `.agents/workflows/create_function_diagram.md` — full scan & first-time generation
- `.agents/workflows/update_diagram.md` — incremental update for changed files only

The workflow files act as the agent's "playbook." Their descriptions serve as semantic triggers for the LLM.

---

## 2. Global Rule (The Auto-Trigger)
Rules are passive constraints that govern agent behavior. They ensure the agent proactively offers mapping and keeps it updated — but only when necessary.

**File:** `GEMINI.md`

Key behaviors enforced by `GEMINI.md`:
- **New workspace**: If `DIAGRAM.md` is missing, the agent suggests running `/create_function_diagram`.
- **Post-task**: After any file modification, the agent checks whether **source code files** changed (`.js`, `.ts`, `.py`, `.go`, `.java`, etc.). If only non-code files changed (docs, configs, markdown), the diagram is left untouched. If code changed, the agent **asks the user for permission** before running `/update_diagram`.
- **Diagram-first research**: Before any codebase investigation, the agent reads `DIAGRAM.md` first.
- **Precision reading**: The agent uses exact line ranges from `DIAGRAM.md` links (`#L10-L25`) to read only a specific function — never the whole file.
- **No unauthorized regen**: The agent never runs the scanner or regenerates `DIAGRAM.md` without explicit user approval.

---

## 3. The Implementation Flow (Step-by-Step)

### Phase 1: Permission Gate
Before any scan begins, the agent asks:
> "I will scan the project source files and generate `DIAGRAM.md`. Do you want to proceed?"

The workflow stops immediately if the user declines.

### Phase 2: Intelligent Detection & Generation
When you run `/create_function_diagram`, the agent performs an **Environmental Audit**:

- **Detection**: Scans `package.json`, `go.mod`, `*.py` files, etc. to identify the tech stack.
- **Native-only scripting**: Writes a tailored `scanner.<ext>` into your `.antigravity/` folder using the project's own runtime (e.g., `scanner.js` for Node.js). No foreign runtimes are introduced.
- The scanner detects `name`, `parameters`, `startLine`, and `endLine` for every function, plus import/dependency relationships between files.

### Phase 3: Semantic JSON Extraction
The agent executes the generated scanner to create a structured "source of truth":

- Output: `.antigravity/scan_result.json` — function names, parameters, line numbers, and file dependencies.
- For **each function**, the agent reads **only that function's lines** (using `startLine`/`endLine`) via `view_file` with `StartLine`/`EndLine` arguments — not the entire file.
- After reading the body, the agent writes a concise, specific, plain-English **Duty description** that explains what the function does, its inputs/outputs, and any notable behavior or edge cases.
- All duties are stored in `.antigravity/cache.json`.

> ⚠️ Generic category labels like "Core/Helper Logic" or "Data Access" are **forbidden** as the sole duty description. Every duty must be a specific, human-readable explanation.

### Phase 4: Artifact Rendering
The agent transforms the scan JSON + duty cache into `DIAGRAM.md`, following a strict 3-section template:

1. **Title + description** — `# Project Function Diagram` heading + one summary sentence.
2. **Mermaid `classDiagram` block** — each source file becomes a `class` node listing its exported functions with `+functionName(params)` syntax. Dependency arrows (`module_a --> module_b : imports`) show which files import which.
3. **`## Function Details` section** — one `### filename.js` subsection per file, with each function as a bullet: a markdown link to the exact source file and line range (`file:///absolute/path#L<start>-L<end>`), followed by its rich plain-English duty description.

### Phase 5: Smart Maintenance (Incremental Updates)
When `/update_diagram` runs:

- The agent compares each source file's modification time against the `lastScanned` timestamp in `cache.json`.
- **Only changed files are re-scanned.** Unchanged functions keep their existing duty descriptions — they are not re-read or re-described.
- If **no source code files have changed**, the agent prints "No source code changes detected. DIAGRAM.md is already up to date." and stops — no unnecessary regeneration.
- The cache is updated with new/modified function entries and `lastScanned` timestamps. Deleted functions are removed.

---

## 4. Example Maintenance Scenario

**Action:** You ask the agent to "Add a logout feature."

**Execution:** The agent modifies the relevant source files.

**Post-task check:** The agent detects that `.js` source files changed → asks: "Source files were modified. Should I update DIAGRAM.md?"

**If approved:** The agent runs `/update_diagram`, re-scans only the changed files, reads only the new/modified functions' line ranges, writes updated duty descriptions, and regenerates `DIAGRAM.md`. It confirms: "Map updated to reflect new logout logic."

**If declined:** The agent skips the update and leaves `DIAGRAM.md` as-is.