# Hướng Dẫn Chạy Performance Test (`Create` & `Update` Diagram)

Tài liệu này hướng dẫn từng bước để bạn **đo hiệu năng thực tế (token, số lượt gọi tool, thời gian chạy, tỉ lệ link lệch, và chi phí trên model `Gemini 4 Hydrogen — Medium`)** cho cả 2 bước: **Tạo mới (`/create_function_diagram`)** và **Cập nhật (`/update_diagram`)** trên `D:\WorkSpace\extension_app\brower_agent` (hoặc bất kỳ project nào khác).

---

## 0. Chuẩn bị môi trường Test an toàn (Không ảnh hưởng bản gốc)

Khuyến nghị tạo 1 bản sao hoặc 1 git branch riêng để test A/B sạch sẽ:

```powershell
# Tạo bản copy để test (hoặc dùng `git checkout -b test/mapper-v2` trong brower_agent)
Copy-Item -Recurse "D:\WorkSpace\extension_app\brower_agent" "D:\WorkSpace\extension_app\brower_agent_perf_test"
cd "D:\WorkSpace\extension_app\brower_agent_perf_test"
```

---

## 1. Đo Baseline (Trạng thái v1 TRƯỚC khi nâng cấp)

Chạy script đo độc lập trên Windows PowerShell (không cần cài Python/Node trên host):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\WorkSpace\extension_app\antigravity_function_mapper\engine\benchmark_perf.ps1" `
  -ProjectPath "D:\WorkSpace\extension_app\brower_agent_perf_test" `
  -Label "BEFORE_V1" `
  -OutJson ".\bench_before_v1.json"
```

Ghi lại các chỉ số đầu ra:
* `DIAGRAM.md Size` (~10.723 token ở v1)
* `Cold-Start Load` (~10.723 token/phiên)
* `Line-Link Health` (% link bị lệch)

---

## 2. Cài đặt Antigravity Function Mapper v2 vào project test

Đứng tại thư mục gốc của `brower_agent_perf_test` và chạy:

```powershell
D:\WorkSpace\extension_app\antigravity_function_mapper\setup.bat
```

Lệnh này sẽ cài:
* `.agents\rules\GEMINI.md` (v2 — Smart Diagram-First + đọc kèm header)
* `.agents\workflows\create_function_diagram.md` & `update_diagram.md` (v2)
* `.antigravity\mapper.py` & `.antigravity\mapper.js` (bộ AST Scanner + `bodyHash` Diff + 2-Tier Renderer)

*(Xóa sạch `DIAGRAM.md`, `.antigravity\cache.json`, `.antigravity\scan_result.json` cũ nếu muốn test tạo mới từ con số 0.)*

---

## 3. Performance Test A — Bước TẠO MỚI (`/create_function_diagram`)

### Bước 3.1: Đo tốc độ chạy Engine local/Docker (Pha 0-token)
Nếu chạy bằng Docker container `browser_agent_backend` (hoặc Python/Node local):

```powershell
# Đo thời gian chạy scan + diff (0 token LLM)
Measure-Command {
  docker run --rm `
    -v "D:\WorkSpace\extension_app\brower_agent_perf_test:/workspace" `
    brower_agent-backend sh -c "
      python /workspace/.antigravity/mapper.py scan --root /workspace --host-root d:/WorkSpace/extension_app/brower_agent_perf_test &&
      python /workspace/.antigravity/mapper.py diff --root /workspace --trust-docstrings false
    "
}
```
> **Kiểm tra:** Mở `.antigravity\need_duty.json` để xem số file & symbol cần LLM viết mô tả (so sánh với tổng số hàm). Bạn cũng có thể thử lại với `--trust-docstrings true` (Mode B) để xem lượng symbol giảm thêm ~50%.

### Bước 3.2: Chạy đo thực tế với Model `Gemini 4 Hydrogen (Medium)`
1. Mở thư mục `brower_agent_perf_test` trong Antigravity, chọn model **Gemini 4 Hydrogen (Medium)**.
2. Mở một **cuộc hội thoại hoàn toàn mới** (để đồng hồ đếm token/lượt bắt đầu từ 0).
3. Gõ `/create_function_diagram` và bấm đồng ý khi được hỏi quyền.
4. Sau khi hoàn tất, ghi nhận:
   * **Tổng số lượt gọi tool (Turns)** và **thời gian hoàn tất**.
   * **Token thực tế** (Fresh Input, Cached Input, Output + Thinking) hiển thị trong thống kê phiên hoặc transcript log.
5. Chạy lại script đo hậu kiểm:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\WorkSpace\extension_app\antigravity_function_mapper\engine\benchmark_perf.ps1" `
  -ProjectPath "D:\WorkSpace\extension_app\brower_agent_perf_test" `
  -Label "AFTER_V2_CREATE" `
  -OutJson ".\bench_after_create.json"
```

---

## 4. Performance Test B — Bước CẬP NHẬT (`/update_diagram`)

Thực hiện tuần tự **3 kịch bản thực chiến** để đo đúng hiệu quả của `bodyHash` + Deterministic Renderer:

### Test Case U1: Dịch chuyển số dòng thuần túy (Pure Line-Shift — Kỳ vọng: 0 token LLM!)
Thêm 10 dòng trống hoặc comment ở đầu `backend\orchestrator\agent_loop.py` (không sửa thân hàm nào):

```powershell
$p = "D:\WorkSpace\extension_app\brower_agent_perf_test\backend\orchestrator\agent_loop.py"
$txt = [System.IO.File]::ReadAllText($p)
[System.IO.File]::WriteAllText($p, ("# perf test line shift`n" * 10) + $txt)
```

Chạy `scan` → `diff` (hoặc gõ `/update_diagram` trong chat mới):
* **Kỳ vọng đạt chuẩn:**
  * `diff` in ra `auto_shifted=8` (hoặc toàn bộ số method của `agent_loop.py`), `NEED_LLM: 0 symbols`, và dòng **`NO_LLM_NEEDED`**.
  * Workflow nhảy thẳng sang `render` → cập nhật toàn bộ `#Lstart-Lend` trong `.antigravity/maps/backend_orchestrator.md` với **0 lượt đọc file code** và **0 token viết mô tả**.

### Test Case U2: Sửa logic 1 hàm + lệch dòng file khác (Kỳ vọng: Giảm >80% quota)
1. Giữ nguyên thay đổi lệch dòng ở `agent_loop.py` (hoặc thêm 5 dòng ở đầu `sidepanel.js`).
2. Sửa nội dung bên trong đúng 1 hàm (ví dụ thêm 1 dòng log/kiểm tra điều kiện trong `clean_search_title` ở `backend\tools\search_tool.py`).
3. Mở chat mới trên **Gemini 4 Hydrogen (Medium)** và chạy `/update_diagram`.
4. **Kỳ vọng đạt chuẩn:**
   * `need_duty.json` chỉ chứa **đúng 1 file (`backend/tools/search_tool.py`) và 1 hàm (`clean_search_title`)**.
   * Model chỉ đọc đúng 1 file đó, ghi `duty_patch.json` (~1–2 câu, ~100 token), rồi chạy `render`.
   * Không phải viết lại `cache.json` hay `DIAGRAM.md`.

### Test Case U3: Kiểm tra sức khỏe Link sau khi Update
Chạy lại `benchmark_perf.ps1`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\WorkSpace\extension_app\antigravity_function_mapper\engine\benchmark_perf.ps1" `
  -ProjectPath "D:\WorkSpace\extension_app\brower_agent_perf_test" `
  -Label "AFTER_V2_UPDATE" `
  -OutJson ".\bench_after_update.json"
```
* **Kỳ vọng đạt chuẩn:** `Line-Link Health: 0 stale / N links (0% stale)`.

---

## 5. Bảng ghi nhận kết quả A/B Test (Mẫu đối chiếu)

Bạn có thể điền số đo thực tế từ 2 file JSON (`bench_before_v1.json` vs `bench_after_create.json` / `bench_after_update.json`) và thống kê token của Antigravity vào bảng sau:

| Chỉ số KPI | v1 (Trước cải tiến) | v2 — Mode A (`trustDoc=false`) | v2 — Mode B (`trustDoc=true`) | Mức cải thiện (%) |
| :--- | :---: | :---: | :---: | :---: |
| **Create — Tổng lượt (Turns)** | ~18 (song song) / ~118 (tuần tự) | *Điền số đo* (mục tiêu: ~6) | *Điền số đo* (mục tiêu: ~5) | |
| **Create — Output + Thinking (tok)** | ~37.270 | *Điền số đo* (mục tiêu: ~7.900) | *Điền số đo* (mục tiêu: ~5.150) | |
| **Create — Chi phí (`hydrogen-medium`)** | `~$0.45` | *Điền số đo* (mục tiêu: `~$0.19`) | *Điền số đo* (mục tiêu: `~$0.15`) | |
| **Update U1 (Pure Line-Shift)** | `~$0.25` | *Điền số đo* (mục tiêu: **0 LLM write**) | **0 LLM write** | |
| **Update U2 (Sửa 1 hàm + lệch dòng)** | `~$0.25` | *Điền số đo* (mục tiêu: `~$0.04`) | *Điền số đo* (mục tiêu: `~$0.04`) | |
| **Cold-Start Map Load (tok/phiên)** | 10.723 | *Điền số đo* (mục tiêu: ~3.000–3.400) | *Điền số đo* (mục tiêu: ~3.000–3.400) | |
| **Tỉ lệ Link bị lệch (Stale %)** | 7–13% | **0%** | **0%** | |
