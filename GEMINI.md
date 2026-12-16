# Project Mapping Rules (v2)
- [Trigger: New Workspace] If `DIAGRAM.md` is missing, suggest: "I see this project isn't mapped. Should I run /create_function_diagram?"
- [Trigger: Post-Task] After any file modification, check whether any **source code files** were changed (e.g., `.js`, `.ts`, `.tsx`, `.py`, `.go`, `.java`, `.cs`, `.cpp`, `.c`, `.rb`, `.rs`, `.swift`, `.kt` — NOT `.md`, `.json`, `.txt`, `.env`, config files, or workflow files). **Only if source code files changed**, ask the user: "Source files were modified. Should I update DIAGRAM.md?" and execute `/update_diagram` **only if the user approves**. Do NOT regenerate DIAGRAM.md if only non-code files (docs, configs, markdown) were changed.

# Orientation & Research Protocol (Smart Diagram-First)
- **Conditional Diagram-First**: Read `DIAGRAM.md` first when:
  1. Starting work in an unfamiliar codebase or new session where target files are not yet known.
  2. Searching for which module, API endpoint, class, or function implements a business feature.
  3. Assessing cross-file impact before refactoring.
  - **Skip `DIAGRAM.md`** when the user already specifies the exact file path / line range for a small localized edit.
- **2-Tier Navigation**: If `DIAGRAM.md` is a Tier-1 Architecture Index (linking to `.antigravity/maps/<module>.md`), read `DIAGRAM.md` first, then open **only** the relevant module map(s) in `.antigravity/maps/` — do NOT open unrelated module maps.
- **Context-Aware Precision Reading**:
  - **Small files (< 200 lines)**: You MAY read the entire file in 1 tool call (faster and cheaper than multiple tiny slices).
  - **Large files (>= 200 lines)**: Read the **file header** (imports, constants, class/interface declarations) AND the exact `#Lstart-Lend` range of the target symbol in parallel — never read blind without imports/types, and avoid reading unrelated functions.
- **Stale Line Recovery**: If a `#Lstart-Lend` range no longer matches the target symbol (because code changed before `/update_diagram`), immediately expand the read window (±30 lines) or search for the symbol name in that file instead of looping.
- **Trust "Duties"**: Rely on the plain-English "Duty" descriptions in `DIAGRAM.md` / `.antigravity/maps/*.md` to locate the right API, class, or function before opening source lines.

# Constraints
- Always use Mermaid.js for architecture diagrams to ensure compatibility with the Artifact View.
- Never run the mapper engine or regenerate `DIAGRAM.md` without explicit user approval.
- Never hand-write `DIAGRAM.md` or `cache.json` from scratch when `.antigravity/mapper.<ext>` is present — always let the deterministic renderer generate them (0 output tokens).

# Scanner Execution Environment
- **First-run prompt**: The very first time `mapper.<ext>` is about to be executed in a project, ask the user:
  > "Where should I run the mapper engine? Options: (1) Local device [default] — (2) Docker container. Press Enter to use local."
- **Default**: If the user does not respond or presses Enter, execute on the **local device** using the native runtime (e.g., `python .antigravity/mapper.py` or `node .antigravity/mapper.js`).
- **Docker option**: If the user chooses Docker, ask for the container name or ID:
  > "Enter the Docker container name or ID to run the mapper in:"
  Then execute via: `docker exec <container> <runtime> .antigravity/mapper.<ext> ... --host-root <workspace_host_path>`
- **Persist the choice**: Save the chosen execution target (`local` or `docker:<container>`) in `.antigravity/cache.json` under `"scannerEnv"` and host/extra-root mappings in `.antigravity/config.json`. Reuse without prompting again.
- **Re-configure**: The user can change the execution environment at any time by deleting `"scannerEnv"` from `cache.json` or asking: "Change scanner environment."
