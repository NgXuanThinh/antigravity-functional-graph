# Đề Xuất Cải Tiến Kiến Trúc & Đánh Giá Hiệu Năng Thực Tế (`antigravity_function_mapper`)

> **Mục tiêu tài liệu:** Đặc tả chi tiết các giải pháp nâng cấp cho `antigravity_function_mapper` và kiểm chứng định lượng (token, số lượt gọi tool, chi phí/quota trên model **Gemini 4 Hydrogen — Medium**) dựa trên số liệu đo trực tiếp từ dự án thực tế `D:\WorkSpace\extension_app\brower_agent`.

---

## Phần 1: Nguyên Tắc Thiết Kế Cốt Lõi

Dựa trên phân tích ưu/nhược điểm và các tiêu chí thực chiến:
1. **Giữ nguyên giải thích ngữ nghĩa (Duty) cho API / Class / Exported Function:** Không biến `DIAGRAM.md` thành danh sách tên hàm thuần AST khô khan — model vẫn phải đọc hiểu được *ý đồ nghiệp vụ* của từng API/Class ngay trên bản đồ.
2. **Không chạy tiến trình nền (Zero-Daemon / Zero-DB):** Không dựng Graph DB (Neo4j/Docker) hay MCP Server chạy ngầm gây ngốn RAM/CPU và phát sinh "thuế tool schema" + vòng lặp query nhiều lượt.
3. **Tối ưu quota tối đa cho mô hình có Thinking (`hydrogen-medium`):** Mọi việc mang tính máy móc (quét AST, tính hash, cập nhật số dòng, render Markdown/Mermaid) do **script local xử lý (0 token)**; LLM chỉ làm đúng phần cần trí tuệ (viết câu mô tả nghiệp vụ ngắn).

---

## Phần 2: Mô Tả Chi Tiết 4 Giải Pháp Cải Tiến

### Giải pháp 1: Tách vai trò Script vs. LLM & Cơ chế `bodyHash`

#### Điểm nghẽn hiện tại
* `create_function_diagram.md` yêu cầu gọi `view_file` lẻ cho từng hàm (1 hàm = 1 tool call).
* LLM phải tự xuất lại toàn bộ `.antigravity/cache.json` và toàn bộ `DIAGRAM.md` bằng output token (đắt gấp 5 lần input token trên `hydrogen-medium`).
* `update_diagram.md` yêu cầu đọc và mô tả lại mọi hàm bị dịch chuyển `startLine`/`endLine`, dù thân hàm không thay đổi.

#### Kiến trúc luồng mới (4 bước)

```mermaid
flowchart LR
    A["1. AST Scanner<br/>(0 token LLM)"] --> B["2. Diff & bodyHash Filter<br/>(0 token LLM)"]
    B --> C["3. LLM đọc theo FILE<br/>xuất duty_patch.json nhỏ"]
    C --> D["4. Deterministic Renderer<br/>tự sinh DIAGRAM.md + maps/*.md<br/>(0 token LLM)"]
```

1. **Scanner xuất `scan_result.json` giàu metadata (0 token):**
   Mỗi symbol (`class`, `method`, `function`, `route`, `type`) gồm:
   ```json
   {
     "id": "backend/main.py::chat_endpoint",
     "kind": "route",
     "httpRoute": "POST /api/chat",
     "exported": true,
     "loc": 43,
     "startLine": 68,
     "endLine": 111,
     "bodyHash": "a7f3c91b...",
     "docComment": "Serves SSE streaming responses for user queries...",
     "calls": ["AgentOrchestrator.execute_stream"]
   }
   ```
   * `bodyHash` được băm (SHA-256 rút gọn) từ phần thân hàm sau khi chuẩn hóa khoảng trắng thừa, nên **lệch dòng hoặc đổi format sẽ không đổi hash**.

2. **Script lọc Delta tự động phân loại 4 nhóm (0 token):**
   * **Unchanged (`bodyHash` trùng `cache.json`):** Giữ nguyên `duty` cũ, script tự cập nhật `startLine`/`endLine` mới. (**0 token LLM**)
   * **Trivial helper (`exported: false` & `loc <= 10`, hoặc `__init__` đơn giản):** Chỉ liệt kê chữ ký, không đốt quota viết Duty dài. (**0 token LLM**)
   * **Auto-doc (tùy chọn `trustDocstrings: true` trong `.antigravity/config.json`):** Hàm đã có docstring/JSDoc rõ ràng (`>= 25` ký tự) được lấy trực tiếp làm `duty`. (**0 token LLM**)
   * **Needs-LLM (`need_duty.json`):** Chỉ gồm **Module mới**, **Class**, **API Route**, và **Public/Complex Function** chưa có mô tả hoặc đổi `bodyHash`.

3. **LLM đọc theo lô (Batch theo File) & chỉ ghi `duty_patch.json`:**
   * Đọc cả file (song song 5–7 file/lượt) thay vì đọc lẻ từng hàm → giảm số lượt tương tác (giảm cả cached input lẫn **thinking tokens của `hydrogen-medium`**), đồng thời LLM thấy toàn bộ ngữ cảnh class/imports để giải thích ý nghĩa chính xác hơn.
   * LLM chỉ ghi 1 file patch nhỏ chứa cặp `id -> duty` (~1–2 câu ngắn):
     ```json
     {
       "modules": {
         "backend/orchestrator": "Điều phối vòng lặp ReAct, quản lý model, SSE stream và Reverse RPC."
       },
       "symbols": {
         "backend/main.py::chat_endpoint": "POST /api/chat — Phục vụ phản hồi streaming SSE cho truy vấn người dùng với cơ chế debounce 800ms."
       }
     }
     ```

4. **Renderer Script tự động cập nhật `cache.json` & sinh Markdown (0 token):**
   * Gộp `duty_patch.json` vào `cache.json`, xóa các symbol đã bị xóa trong code, và tự render toàn bộ `DIAGRAM.md` (cùng `.antigravity/maps/*.md` nếu ở chế độ 2 tầng).
   * Loại bỏ hoàn toàn output token dùng để gõ lại Mermaid/Markdown và chấm dứt lỗi sai format/lệch dòng.

#### Rủi ro & cách kiểm soát
* Nếu repo có docstring cũ bị lỗi thời hoặc viết qua loa (ví dụ `// helper`), bật `trustDocstrings: true` có thể làm giảm chất lượng mô tả.
* **Giải pháp:** Mặc định để `trustDocstrings: false` (Mode A — LLM tự viết mô tả cho mọi Class/API/Exported/Complex); cho phép người dùng bật `trustDocstrings: true` (Mode B) với dự án được tài liệu hóa tốt để tiết kiệm thêm ~25% chi phí tạo mới.

---

### Giải pháp 2: Nâng cấp Scanner từ Regex thô sang Bộ Parser chuẩn đóng gói sẵn

#### Điểm nghẽn hiện tại
* Mỗi dự án mới, LLM phải tự sinh lại `scanner.<ext>` từ đầu (tốn ~1.700–2.000 output token + thinking).
* Scanner regex/đếm ngoặc thủ công dễ sai số dòng (đếm cả `{`/`}` trong chuỗi hoặc regex literal) và bỏ sót `class` methods, `async () =>`, TypeScript `interface`/`type`, và **API endpoints** (`@app.post`, `router.get`).
* Trong `brower_agent`, `scanner.py` hiện tại đã **bỏ sót hoàn toàn** `backend/tools/calculator_tool.py` (161 dòng) và `shared/contracts/types.ts` (70 dòng, 9 interface giao tiếp FE–BE), đồng thời không hiển thị đường dẫn HTTP route của `backend/main.py`.

#### Thiết kế mới (Vẫn Native-Only, 0 cài thêm dependency nặng)
Đóng gói sẵn thư mục `scanners/` trong `antigravity_function_mapper`:
* **`scanners/scanner.py` (Python):** Dùng `ast` chuẩn của Python → bắt chính xác `class`, `def`, `async def`, decorators (`@app.get/post`, `@router.*`), docstring (`ast.get_docstring`), `imports`, và lời gọi hàm (`ast.Call`).
* **`scanners/scanner.go` (Go):** Dùng `go/parser` + `go/ast` chuẩn của Go.
* **`scanners/scanner.js` (JS / TS):**
  * Nếu dự án có sẵn `typescript` trong `node_modules` → dùng `ts.createSourceFile()` (AST chuẩn cho cả JS/TS/JSX/TSX).
  * Nếu là Pure JS không có `typescript` → dùng tokenizer state-machine đã kiểm thử (bỏ qua string/comment/regex literal khi đếm khối, bắt được `class`, method, `async` arrow, `export`, route Express/Fastify).
* **Đa ngôn ngữ trong cùng 1 repo (Polyglot):** Một repo thực tế như `brower_agent` có cả Python + JS + TS. Scanner runner cho phép chạy nối tiếp các parser theo extension có trong dự án rồi gộp chung vào 1 `scan_result.json` duy nhất.
* **Fallback:** Với ngôn ngữ chưa có template (Rust, C#, PHP...), giữ lại cơ chế LLM tự sinh scanner tuân theo schema JSON cố định.

---

### Giải pháp 3: Static Markdown 2 Tầng (Chống phình context, 0 tiến trình chạy nền)

#### Điểm nghẽn hiện tại
* Trên `brower_agent` (chỉ mới 21 file production), `DIAGRAM.md` đã nặng **38.602 ký tự (~10.723 token)** với 346 dòng và 1 khối Mermaid chứa 112 hàm.
* Mỗi phiên chat mới (cold-start) mở `DIAGRAM.md` đã lập tức nạp ~10.700 token vào context (và mang theo suốt các lượt chat sau đó).

#### Thiết kế mới — Tự động chuyển đổi theo quy mô

1. **Chế độ 1 tầng (Repo nhỏ: ≤ 15 file code và ≤ 80 symbols):**
   * Xuất **1 file `DIAGRAM.md` duy nhất** (~1.500–3.500 token). Model đọc 1 lượt là xong.

2. **Chế độ 2 tầng (Repo vừa & lớn: > 15 file code hoặc > 80 symbols — áp dụng cho `brower_agent`):**
   * **Tầng 1 — `DIAGRAM.md` gốc (Mục lục Kiến trúc, luôn < 150 dòng / ~1.300–1.500 token):**
     * `## Project Environment`: Stack, Docker/Local runtime, lệnh chạy/test.
     * `## Module Architecture`: Mermaid `flowchart LR` **cấp module** (7–10 node, cực dễ đọc).
     * `## Public APIs & Entry Points`: Liệt kê rõ các HTTP endpoint (`POST /api/chat`, `POST /api/tool-result`...) và entry point phía client.
     * `## Modules Overview`: Mỗi module gồm **1 câu mô tả nghiệp vụ**, số file/symbol, và link sang file chi tiết `.antigravity/maps/<module>.md`.
     * `## Core Shared Hubs`: Top 5–8 file được import nhiều nhất (tính bằng `inDegree`, 0 token).
   * **Tầng 2 — `.antigravity/maps/<module>.md` (Chi tiết từng module, mỗi file ~1.200–2.200 token):**
     * Sơ đồ phụ thuộc nội bộ module.
     * **Đầy đủ giải thích ý nghĩa (Duty)** cho từng Class, API, Exported Function, Type Contract + `Calls`/`Called by` + link dòng chính xác.

#### Quy trình model định hướng với 2 tầng
* Lượt 1: Đọc `DIAGRAM.md` (~1.350 token) → xác định ngay module mục tiêu.
* Lượt 2: Đọc đúng 1 file `.antigravity/maps/<module>.md` (~1.700 token) → nắm rõ ý nghĩa API/Class và vị trí dòng.
* **Tổng context đọc bản đồ:** **~3.050 token** (thay vì **10.723 token** — giảm **71,5%**, không tốn RAM chạy nền, không cần MCP/CLI).

---

### Giải pháp 4: Tinh chỉnh Luật Hành Vi trong `GEMINI.md` & Chuẩn hóa Repo

1. **Smart Diagram-First (Có điều kiện):**
   * Bắt buộc đọc `DIAGRAM.md` khi mới tiếp cận codebase, tìm API/tính năng theo nghiệp vụ, hoặc đánh giá tác động refactor.
   * **Được phép bỏ qua `DIAGRAM.md`** khi người dùng đã chỉ đích danh file/dòng cần sửa cho tác vụ nhỏ cục bộ.
2. **Context-Aware Precision Reading (Hết mù ngữ cảnh):**
   * File `< 200` dòng: Cho phép đọc nguyên file trong **1 tool call** (trên `brower_agent` có **12/21 file** thuộc nhóm này).
   * File `>= 200` dòng: Đọc song song **phần Header (imports, constants, class/interface header)** + **khoảng dòng `#Lstart-Lend` của hàm** trong cùng 1 lượt.
3. **Tự phục hồi khi lệch dòng (Stale Line Recovery):** Nếu đọc `#Lstart-Lend` thấy lệch vị trí (do người dùng chưa chạy `/update_diagram`), model tự mở rộng ±30 dòng hoặc tìm tên symbol ngay.
4. **Relative Path trong `cache.json`:** Lưu đường dẫn tương đối để team dùng chung qua Git; renderer tự ghép với root hiện tại khi tạo link click được.
5. **Sửa các lỗi sẵn có trong repo `antigravity_function_mapper`:**
   * Xóa khai báo biến lặp và dòng `%SKILLS_DIR%` chưa định nghĩa trong `setup.bat` / `setup.sh`.
   * Sửa lỗi escape markdown ```` \`\`\` ```` trong `.agents/workflows/update_diagram.md`.
   * Đồng nhất mô tả `/update_diagram` (incremental update) giữa `SKILL.md`, `functional_mapper_implementation.md` và các workflow.

---

## Phần 3: Đánh Giá Hiệu Năng Thực Tế Trên `brower_agent`

### 3.1. Số liệu đo trực tiếp trên `D:\WorkSpace\extension_app\brower_agent`

Toàn bộ chỉ số dưới đây được đo trực tiếp từ file nguồn thực tế của `brower_agent` (không tính thư mục `logs/`, `backend/tests/`):

| Hạng mục đo thực tế | Giá trị đo được | Ghi chú |
| :--- | :---: | :--- |
| **Tổng file code production** (`.py`, `.js`, `.ts`) | **21 file** | 12 file `< 200` dòng; 9 file `>= 200` dòng |
| **Tổng dòng code / ký tự production** | **5.848 dòng** / **240.444 ký tự** | Ước lượng **~66.790 token** (tỉ lệ `3,6` ký tự/token cho code) |
| **Số module theo cấu trúc thư mục** | **8 module** | `backend`, `backend/context`, `backend/orchestrator`, `backend/tools`, `extension/background`, `extension/content`, `extension/sidepanel`, `shared/contracts` |
| **File `DIAGRAM.md` hiện có** | **346 dòng / 38.602 ký tự** | **~10.723 token** (hoặc `9.650–11.029` token tùy tokenizer) |
| **File `.antigravity/cache.json` hiện có** | **1.014 dòng / 41.153 ký tự** | **~11.431 token** (112 hàm, trung bình 111 ký tự/Duty) |
| **File `.antigravity/scan_result.json` hiện có** | **933 dòng / 25.773 ký tự** | **~7.159 token** (quét được 19 file, 112 hàm/method) |
| **File `.antigravity/scanner.py` hiện có** | **190 dòng / 6.929 ký tự** | **~1.925 token** |
| **Tổng thân 112 hàm đã quét** | **4.181 dòng / 170.287 ký tự** | **~47.302 token** |
| **Hàm ngắn `LOC <= 10`** | **38 / 112 hàm** (33,9%) | Trong đó có 8 `__init__`, 15 private `_fn`, nhiều UI helper 2–5 dòng |
| **Hàm có sẵn docstring/JSDoc `>= 25` ký tự** | **56 / 112 hàm** (50,0%) | Có thể tái sử dụng ngay ở Mode B |

#### Các lỗi thực tế phát hiện ngay trên `brower_agent/DIAGRAM.md` hiện tại
1. **15 / 112 link dòng bị lệch (13,4% stale links):** Ví dụ `backend/orchestrator/agent_loop.py#L368` trỏ vào `_run_react_loop`, nhưng thực tế file hiện đã tăng lên **1.018 dòng** (thay vì kết thúc ở L705) và dòng 368 giờ nằm giữa một đoạn code khác (`ledger.append(entry)`).
2. **Bỏ sót 2 file production quan trọng:**
   * `backend/tools/calculator_tool.py` (161 dòng, 6 hàm + 1 class `CalculateInput`).
   * `shared/contracts/types.ts` (70 dòng, 9 exported interface/type làm contract giữa Extension và FastAPI).
3. **Thiếu thông tin HTTP Route:** `backend/main.py` có 6 decorator route (`GET /`, `GET /health`, `POST /api/chat`, `POST /api/tool-result`, `POST /api/cache/clear`, `POST /api/session/clear`) nhưng `DIAGRAM.md` chỉ hiển thị tên hàm Python mà không có method/URL.
4. **Lọt mô tả chung chung:** Dòng 289 của `DIAGRAM.md` (`clean_search_title`) ghi `"Executes module-specific logic."` dù rule cấm mô tả chung chung.

---

### 3.2. Mô hình tính Token & Chi phí cho **Gemini 4 Hydrogen (Medium)**

#### Đơn giá & giả định chuẩn hóa (công khai & minh bạch)
* **Đơn giá API `Gemini 4 Hydrogen` (Standard / Global):**
  * **Fresh Input (token mới):** `$1.50 / 1M tokens`
  * **Cached Input (implicit context caching — tiết kiệm 95%):** `$0.075 / 1M tokens`
  * **Output + Thinking Tokens:** `$7.50 / 1M tokens` *(gấp 5 lần Fresh Input và gấp 100 lần Cached Input)*
* **Tác động đặc thù của mức suy luận `Medium` (`hydrogen-medium`):**
  * Mỗi lượt gọi model (turn) ở chế độ `medium` tiêu tốn thêm **~300–500 thinking tokens** cho lượt đọc/gọi tool thông thường, và **~800–1.000 thinking tokens** cho lượt tổng hợp/ghi file lớn — toàn bộ đều tính theo giá Output (`$7.50 / 1M`).
  * Vì vậy, **càng nhiều lượt gọi tool (turns) thì chi phí thinking + cached prefix càng phình to.**
* **Prefix nền của phiên Antigravity** (system prompt + tool schemas + `GEMINI.md` + workflow): giả định chuẩn **10.000 tokens**.
* **Tỉ lệ chuyển đổi ký tự → token:** `3,6` ký tự/token cho source code và JSON (khớp gần sát với `3,5` mà chính `brower_agent/backend/context/token_manager.py` đang dùng).

---

### 3.3. Benchmark 1 — Tạo mới hoàn toàn (`/create_function_diagram`) trên `brower_agent`

So sánh 4 kịch bản tạo mới từ đầu trên **Gemini 4 Hydrogen (Medium)**:
* **Baseline 1A (Hiện tại — đúng nguyên văn Step 4: đọc 1 hàm/lượt):** 112 lượt `view_file` + 6 lượt setup/scan/ghi `cache.json` & `DIAGRAM.md` = **118 lượt**.
* **Baseline 1B (Hiện tại — tối ưu song song ~10 hàm/lượt):** 12 lượt `view_file` song song + 6 lượt setup/scan/ghi = **18 lượt**.
* **Cải tiến — Mode A (`trustDocstrings: false`):** Scanner AST đóng gói sẵn (0 token) → LLM đọc đủ **21 file** (bao gồm cả `calculator_tool.py` & `types.ts`) trong 3 lượt song song → xuất `duty_patch.json` cho **108 symbol + 8 module** → Renderer tự xuất `DIAGRAM.md` (Tầng 1) + 8 file `maps/*.md` (0 token) = **6 lượt**.
* **Cải tiến — Mode B (`trustDocstrings: true`):** Như Mode A nhưng tái sử dụng 56 docstring `>= 25` ký tự → LLM chỉ cần đọc **14 file** (54.106 token) trong 2 lượt song song → xuất `duty_patch.json` cho **52 symbol + 8 module** = **5 lượt**.

| Kịch bản (`hydrogen-medium`) | Số lượt (Turns) | Fresh Input (tok) | Cached Input (tok) | Tổng Input xử lý (tok) | Visible Output (tok) | Medium Thinking (tok) | Tổng Output tính phí (tok) | **Tổng Token xử lý (In+Out)** | **Chi phí (có Cache 95%)** | **Chi phí (nếu Miss Cache)** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline 1A** *(Hiện tại, 1 hàm/lượt)* | 118 | 73.604 | 5.843.500 | 5.917.104 | 28.570 | 43.250 | 71.820 | **5.988.924** | **`$1.0873`** | **`$9.4143`** |
| **Baseline 1B** *(Hiện tại, ~10 hàm/lượt)* | 18 | 73.660 | 779.420 | 853.080 | 27.820 | 9.450 | 37.270 | **890.350** | **`$0.4485`** | **`$1.5591`** |
| **Cải tiến — Mode A** *(LLM viết đủ Duty, 21 file)* | **6** | 79.090 | 198.229 | 277.319 | 4.800 | 3.100 | **7.900** | **285.219** | **`$0.1928`** | **`$0.4752`** |
| **Cải tiến — Mode B** *(Tận dụng Docstring, 14 file)* | **5** | 65.806 | 128.959 | 194.765 | 2.750 | 2.400 | **5.150** | **199.915** | **`$0.1470`** | **`$0.3308`** |

#### Nhận xét mấu chốt từ Benchmark 1
* **Vì sao Baseline 1B vẫn đắt gấp ~2,3 lần Mode A (`$0.4485` vs `$0.1928`) dù đã gọi song song?**
  Nhìn vào cột **Tổng Output tính phí (`$7.50/1M`)**: Baseline 1B phải tốn **37.270 output+thinking tokens** (chiếm **`$0.2795`**, tức **62% tổng hóa đơn**!) chủ yếu vì LLM phải tự gõ lại `scanner.py` (~1.950 tok), `cache.json` (~11.430 tok) và `DIAGRAM.md` (~10.720 tok), cộng 9.450 thinking tokens cho 18 turns.
* **Cải tiến Mode A** (vẫn giữ LLM tự viết mô tả ý nghĩa cho 100% Class/API/Exported/Complex và phủ rộng hơn 2 file bị sót):
  * So với **Baseline 1B (song song)**: giảm **68,0%** tổng token xử lý, giảm **78,8%** Output+Thinking token, giảm **57,0%** chi phí có cache (và **69,5%** nếu không có cache).
  * So với **Baseline 1A (tuần tự)**: giảm **95,2%** tổng token xử lý và giảm **82,3%** chi phí có cache.
* **Cải tiến Mode B** (tận dụng docstring sẵn có): giảm **77,5%** tổng token xử lý, giảm **86,2%** Output+Thinking token và giảm **67,2%** chi phí so với Baseline 1B (chỉ còn **`$0.1470`** để lập bản đồ toàn bộ dự án `brower_agent`).

---

### 3.4. Benchmark 2 — Chi phí Bảo trì (`/update_diagram`)

**Kịch bản thực tế thường gặp trên `brower_agent`:** Thêm 10 dòng cấu hình/import ở đầu file `backend/orchestrator/agent_loop.py` (làm lệch dòng toàn bộ 8 hàm bên dưới) và sửa logic 1 hàm trong `backend/tools/search_tool.py`.

| Kịch bản Update (`hydrogen-medium`) | Số lượt | Fresh Input | Cached Input | Output + Thinking | Tổng Token | **Chi phí (có Cache 95%)** | **Chi phí (Miss Cache)** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Thiết kế hiện tại** *(đọc lại 8 hàm lệch dòng + 1 hàm sửa + LLM ghi lại cả `cache.json` & `DIAGRAM.md`)* | 5 | 32.560 | 105.610 | 26.050 | **164.220** | **`$0.2521`** | **`$0.4026`** |
| **Thiết kế cải tiến** *(`bodyHash` tự dịch dòng `agent_loop.py` 0 tok + LLM chỉ đọc `search_tool.py`, xuất 1 dòng patch + Renderer 0 tok)* | **4** | 15.450 | 36.750 | **1.950** | **54.150** | **`$0.0406`** | **`$0.0929`** |
| **Mức tiết kiệm** | -20% | -52,5% | -65,2% | **-92,5%** | **-67,0%** | **-83,9%** | **-76,9%** |

> **Kết luận quan trọng:** Với thiết kế hiện tại, **chỉ 2 lần `/update_diagram` (`$0.504`) đã đắt hơn cả chi phí tạo mới hoàn toàn (`$0.448`)**. Với thiết kế cải tiến (`bodyHash` + Renderer), mỗi lần cập nhật chỉ tốn **`$0.04`** (giảm **83,9%**), khiến việc giữ bản đồ luôn mới trở nên khả thi trong công việc hàng ngày.

---

### 3.5. Benchmark 3 — Chi phí Đọc Cold-Start qua 10 phiên làm việc mới

Giả sử bạn mở **10 phiên chat mới** trên `brower_agent` (mỗi phiên trung bình kéo dài 6 lượt nên nội dung bản đồ đọc ở lượt 1 sẽ nằm trong cached prefix thêm 5 lượt tiếp theo):

| Phương pháp đọc bản đồ đầu phiên | Kích thước bản đồ nạp/phiên | Tổng Input mang theo (10 phiên × 6 lượt) | Chi phí chỉ riêng tiền mang bản đồ (10 phiên, Cache 95%) |
| :--- | :---: | :---: | :---: |
| **Hiện tại** *(Đọc nguyên `DIAGRAM.md` 1 tầng)* | **10.723 token** | **643.380 token** | **`$0.2010`** |
| **Cải tiến 2 tầng** *(Đọc `DIAGRAM.md` L1 ~1.350 tok + TB 1,2 file `maps/<mod>.md` ~2.050 tok)* | **~3.400 token** | **204.000 token** | **`$0.0638`** (**-68,3%**) |

#### Đánh giá điểm hòa vốn (ROI) trên `brower_agent`
* Nếu **không có bản đồ**, mỗi phiên cold-start agent thường tốn ~3–4 lượt mò `ls`/`grep`/đọc nhầm 4–5 file (~25.000 fresh input + ~1.500 medium thinking ≈ **`$0.05–$0.07`/phiên**).
* Với **Thiết kế cải tiến (Mode A: `$0.193`, Mode B: `$0.147`)**:
  * **Hòa vốn ngay sau ~3–4 phiên làm việc mới**, trong khi chi phí cập nhật mỗi khi sửa code chỉ `~$0.04`.
  * Nếu dự án `brower_agent` tiếp tục phát triển gấp đôi lên 40–50 file, chênh lệch tiết kiệm còn nới rộng hơn nữa nhờ cấu trúc 2 tầng.

---

## Phần 4: Thứ Tự Triển Khai Đề Xuất (Nếu bạn duyệt)

Để giảm rủi ro và kiểm chứng từng bước trên chính `brower_agent`, nên triển khai theo 3 pha gọn nhẹ:

1. **Pha 1 (Lãi quota ngay lập tức — Ưu tiên cao nhất):**
   * Xây `scanners/scanner.py` (AST + `bodyHash` + HTTP route + `docComment`) và `scanners/scanner.js` (hỗ trợ JS + TS contract).
   * Xây script `diff_plan` + `render_diagram` (0 token render, hỗ trợ chế độ 1 tầng / 2 tầng tự động).
2. **Pha 2 (Chuẩn hóa Rule & Workflow):**
   * Cập nhật `GEMINI.md`, `create_function_diagram.md`, `update_diagram.md` theo cơ chế đọc theo file + xuất `duty_patch.json` + luật đọc kèm Header/Imports.
   * Sửa các lỗi nhỏ trong `setup.bat`, `setup.sh`, `SKILL.md`.
3. **Pha 3 (Kiểm thử A/B thực tế trên `brower_agent`):**
   * Chạy thử bộ mới trên 1 bản sao hoặc nhánh test của `brower_agent` để đối chiếu chất lượng `DIAGRAM.md` + `maps/*.md` mới với `DIAGRAM.md` cũ và đo token thực tế từ log của Antigravity.
