# RESOLVE PERFORMANCE ENGINE V2: IMPLEMENTATION, 2026-12-11

Baseline: `RESOLVE_PERFORMANCE_AUDIT.md` và dữ liệu thô trong `.work/audit/out/`. Checkpoint từng phase:
`.work/audit/checkpoints/phase0-2.patch`, `phase0-4.patch`, `phase0-5.patch` (`git diff`, chưa commit).

Lưu ý: các patch này có cả thay đổi song song của một session khác (CLAUDE.md, vtypes, duration, profile, skill
create-doc-mov/doc-edit). Phần của tôi chỉ là các file liệt kê ở mục 1.

**[ĐO]** = đo thật trên Resolve 21.1 / máy này. **[TEST]** = test tự động. **[CHƯA ĐO]** = chưa kiểm chứng.

## 1. File đã sửa

Tổng (không tính 2 file mới): **+476 / −257 dòng**. Code skill giảm 35 dòng nhờ gộp 4 bản append lặp; phần thêm nằm ở
lock, guard, cache và test.

| Phase | File | Thay đổi |
|---|---|---|
| 0 | dvr_cowork/jobs.py | `resolve_lock()`: một transaction lock cho mọi process Resolve. Giữ tới hết process, re-entrant, process con chạy trong lock của cha (env `DVR_RESOLVE_LOCK`), process khác chờ `DVR_LOCK_WAIT` (900 s) rồi dừng và báo ai đang giữ. OS tự nhả khi process chết nên không có lock stale. Không bao giờ nhả sớm vì một call chậm. `writer_begin` dùng lock này. |
| 0 | dvr_cowork/resolve_conn.py | `connect(lock=True)` lấy lock. Chỉ reader thuần truyền `lock=False`: `info`, `doctor`, `at`, `find`, `gaps`, `frames --source`, state.py, plan.py. |
| 0 | dvr_cowork/fullai/core.py | `resolve_lock` dùng chung lock trên. Bỏ hằng `WRITER` (hai handle khóa cùng file trong một process sẽ tự chặn nhau). |
| 0 | dvr_cowork/resolve_ops.py | `guard(project, tl)`: chặn ghi nếu project, timeline (unique id) hoặc video (`DVR_TIMELINE`) không khớp. Chạy trước mọi lần append và export still. |
| 0 | doc-edit/gen_swap.py | **Bug 114-116:** `close_gaps` giờ chạy trên `tl` trước khi trả timeline của user về. |
| 0 | fullai/resolve_ops.py, doc-edit/ledger.py | Guard trước 3 lần append của fullai và trước append master timeline. |
| 1 | resolve_ops.export_frames | Circuit breaker: still đầu tiên lỗi hoặc chậm hơn `[resolve] frame_timeout_s` (8 s) thì dừng cả loạt, các still còn lại báo `circuit open`. Bỏ bước tự mở Color page rồi export lại. |
| 1 | dvr_cowork/cli.py `_timelines` | `at`/`find`/`gaps` không switch/restore timeline nữa (đọc item không cần timeline đang mở, đã kiểm trên 21.1). |
| 1 | doc-edit/ledger.py | `timeline_files` không switch timeline. `done` load project **một lần** trước `check()` (trước đây tới 3 lần). |
| 1 | hide-logo/hide_logo.py | `_relink` duyệt media pool một lần cho cả danh sách (trước đây mỗi file một lần). Close + load project giữ nguyên vì cần để nhả file. |
| 1 | doc-edit/reframe.py | Không có gì để đặt thì không tạo backup. |
| 2 | resolve_ops `append` / `place_exact` | Append theo batch (chunk 50) và có guard. Khi Resolve trả về thiếu kết quả, đọc lại track để xem item nào thật sự đã nằm ở record frame (không retry mù). Độ dài/conform fps đọc lại theo batch; chỉ những item đã đo và xác định sai mới bị xóa và đặt lại (3 vòng). |
| 2 | place.py, fallback_swap.py, gen_swap.py, audio-expert/execute.py, apply_plan (vo-sync) | Gộp 4 bản "append + chỉnh conform" lặp nhau về `place_exact`/`append`. Xóa `fallback_swap.put`, closure `place.put` và vòng retry của execute.py. gen_swap không còn import fallback_swap (module đó chạy code ở mức module). |
| 3 | dvr_cowork/media_cache.py (mới, 177 dòng) | Cache local dùng chung `D:\MediaCache\<ổ>\<đường dẫn gốc>`, bảng `media_cache` / `media_pins` trong `jobs.sqlite3`. `stage` (dry-run mặc định): chỉ file NAS mà plan đặt lên timeline, copy nguyên tử `.part`→rename, `--verify` sha256 ngay lúc copy (một lần đọc NAS), resume, 2 luồng đọc NAS, quota + chừa dung lượng trống. `relink [--back]`: chỉ pool item của timeline video đó, bỏ qua item mà timeline video khác cũng dùng. `status`: bản copy không còn video active nào dùng + lệnh xóa để user tự chạy. |
| 3 | resolve_ops `_norm`, `file_path`, `import_path` | Bản copy cache **đọc ra như đường dẫn NAS** (đổi chuỗi thuần, không tra DB) ở mọi phép so khớp: plan, ledger chống lặp, gen_swap, fallback, license, hide_logo, grade/light plan, `at`/`find`. Mọi `ImportMedia` file library đi qua `import_path` (bản cache nếu đã stage). `offline` vẫn xem đường dẫn thật. |
| 4 | resolve_ops `source_at` / `source_frames`, `frames --source` | QA frame nguồn bằng FFmpeg từ file (bản cache nếu có). Không playhead, page hay lock Resolve. Vị trí nguồn nội suy từ `GetSourceStartFrame/EndFrame` / fps của clip (`GetSourceStartTime` tính theo timecode nguồn, sai cho file có TC ≠ 0). |
| 4 | colorist/grade.py, match.py | FFmpeg trích frame đọc bản cache nếu đã stage. Thuật toán, `ThreadPoolExecutor(6)` và verify loop giữ nguyên (chưa profile). |
| test | fullai/tests/test_shared_lock.py (viết lại), test_media_cache.py (mới), fake_resolve.py (+`GetUniqueId`) | Xem mục 2. |
| config | config.toml | `frame_timeout_s = 8`; mục `[cache]` (root, nas, quota_gb 600, reserve_free_gb 100, readers 2). |

## 2. Test results

- `python -m unittest discover -s dvr_cowork/fullai/tests -t .`: **96/96 OK** (baseline 87). Mới thêm:
  - Hai session thật (subprocess): session B chờ rồi dừng, không chạm gì. Process con của A chạy trong lock của A.
    Khi A kết thúc, lock được nhả, không stale.
  - Guard: timeline khác đang mở, hoặc video khác (`DVR_TIMELINE`), thì **không ghi gì lên cả hai timeline**.
  - `place_exact` batch chunk 2 với clip 30 fps trên timeline 24 fps: độ dài chính xác, đúng thứ tự, không nhân đôi item.
  - Kết quả append thiếu được reconcile từ track, không retry.
  - Breaker: still đầu lỗi thì chỉ có 1 request, không `OpenPage`.
  - `source_at`: track trên cùng được chọn, retime 2× map đúng.
  - Cache: dry-run không copy; copy nguyên tử; `_norm(bản copy) == _norm(NAS)`; resume không copy lại; vượt quota thì
    dừng trước khi copy.
- Selftest OK: place, gen_swap, reframe, grade, light, match, `jobs --selftest`.
- **[ĐO] Resolve thật, project test** (production không bị sửa):

| Kiểm tra | Kết quả |
|---|---|
| Đặt lại đoạn 4 phút (189 item, 84 video, fps hỗn hợp): `put` cũ so với `place_exact` | **Giống hệt từng item** (track, start, end, left offset, media) ở chunk 25, 50, 100, trên cả media local (perf_audit_D) và NAS (perf_audit_H) |
| `frames` production trên H (NAS) | 8/8 OK, 8,6 s. Breaker không bị kích hoạt (NAS lúc này nhẹ tải) |
| `frames --source` trên H | 8/8 OK, 5,4 s, không chạm Resolve. So với still của Resolve: offset có tương quan cao nhất là 0 (±0–6 frame, corr không tăng). Khác biệt còn lại là xử lý ảnh (scale / colour pipeline), đúng mục đích "QA không cần grade" |
| Relink cache (5 file NAS của H) | 5/5 relink. Vị trí timeline không đổi. `file_path` và `_norm` vẫn ra đường dẫn NAS. `--back` 5/5 về đúng như cũ |

## 3. Benchmark trước / sau

| Đo | Trước | Sau | Điều kiện |
|---|---|---|---|
| Append 189 item, media local | 16,0 s (từng item + đọc lại) | **4,8 s** (chunk 50); 5,0 (25); 4,8 (100) | [ĐO] cùng phiên, cùng project D |
| Append 189 item, media NAS | 17,1 s | **5,7 s** (50); 7,1 (25); 4,7 (100) | [ĐO] cùng phiên, project H. NAS nhẹ tải hơn lúc audit (khi đó append từng item mất 58–196 s) |
| QA 8 frame | Resolve still 8,6 s (chiếm Resolve + lock) | `--source` 5,4 s (Resolve rảnh) | [ĐO] cùng project H, hai lần chạy liên tiếp |
| `ledger done`: số lần load project | tới 3 (mỗi lần 7–181 s chặn scripting) | 1 | [đọc code] |
| `at`/`find`/`gaps`: switch timeline | 2 mỗi lệnh (tới 22 s trên NAS, audit) | 0 | [ĐO] đọc item timeline không mở: 0,03–0,5 s |
| Workload khi media local thay vì NAS (tác dụng của cache) | 75 / 131 s, 158–184 mẫu Not Responding | 8 s, 0 mẫu | [ĐO trong audit] B/C so với D. **Chưa đo lại** với timeline relink qua `media_cache` |
| Cache: dung lượng stage theo plan thật 091226 | – | 52 / 71 / 198 / 277 GB (Chann_3/5/2/4); ~1,5–8 h ở 10 MB/s | [ĐO] `stage` dry-run |
| Cache hit giữa 2 video cùng vùng | – | frozen 64 % file / 53 % byte; africa 25 % / 18 % | [ĐO] giao của plan thật |

Batch size: 100 nhanh nhất ở cả hai loại media, 50 gần bằng. Giữ mặc định **50** cho đồng bộ với fullai `append_many`,
và để khi kết quả thiếu thì phạm vi phải reconcile nhỏ hơn.

Chưa đo (không báo cáo số giả):
- Wall-clock toàn pipeline (plan → place → color → done).
- Thời gian color grading.
- Token Claude theo pipeline.
- Số mẫu Not Responding trong lúc place mới.
- Benchmark khi NAS bị tải song song: lần đo này NAS nhẹ, không có job copy đồng thời.

## 4. Rủi ro còn lại

1. **MCP `run_script` không thể bị lock ép buộc.** Đó là server của Blackmagic, không đi qua `connect()`. Guard chặn
   được việc ghi nhầm timeline khi MCP hoặc user đổi timeline giữa chừng, nhưng không ngăn được MCP tự ghi. Quy ước: không
   dùng MCP `run_script` để ghi trong lúc một script `dvr_cowork` đang chạy (`jobs status` cho biết ai giữ lock).
2. Lock giữ suốt vòng đời process. Một process dài (render của `ledger done`, hide_logo) làm script khác chờ tới 900 s
   rồi dừng. Reader thuần không bị chặn.
3. Lồng cha→con dựa vào env `DVR_RESOLVE_LOCK`. Một script chạy tay song song (không phải con) sẽ phải chờ: đúng chủ ý.
4. Cache lookup tin vào bản ghi lúc stage (không stat NAS khi tra). File NAS bị thay sau khi stage chỉ bị phát hiện ở lần
   `stage` sau (so size + mtime).
5. `relink` đổi đường dẫn của pool item. Nếu bản copy bị xóa, timeline sẽ offline: dùng `relink <video> --back --apply`
   trước khi xóa. Item dùng chung với video khác thì không relink.
6. Ghi theo batch đã khớp 189/189 item trên một đoạn thật, nhưng chưa thử trên mọi video và mọi mode (full-AI giữ đường
   `append_many` riêng của nó).
7. Cache không tự xóa (CLAUDE.md rule 5). Quota đầy thì `stage` dừng, `status` liệt kê bản copy không dùng kèm lệnh
   xóa cho anh.

## 5. Cải tiến chưa xác minh / chưa làm

- **Tích hợp vào luồng doc-edit chưa có chữ trong tài liệu.** Một session khác đang sửa `doc-edit/SKILL.md` và
  `CLAUDE.md`, nên tôi không đụng vào. Dòng đề xuất:
  - CLAUDE.md, mục Tools: `media_cache stage <video> [--apply]` (sau plan, trước place; không cần Resolve),
    `media_cache relink <video> [--apply|--back]`, `media_cache status`, `frames --source` (QA nội dung không qua Resolve).
  - doc-edit new-video flow: sau `plan.py`: `.venv/Scripts/python.exe -m dvr_cowork.media_cache stage <video> --apply`
    (place sẽ import bản local); timeline cũ: `media_cache relink <video> --apply`.
- Colorist (`match.py` verify ~1.100 seek + `ExportLUT`, `ThreadPoolExecutor(6)`): chưa profile nên chưa đổi thuật
  toán. Muốn tối ưu thì trước hết chạy `instr.py` trên một lần `match.py verify` thật.
- Worker thường trực (persistent single worker): không cần lúc này. Lock dùng chung + guard đã chặn ghi nhầm, còn chi
  phí đa process chỉ khoảng 0,15 s mỗi process (audit).
- Tự prefetch trong `place`: không làm, vì copy 50–280 GB trong lúc giữ lock Resolve sẽ chặn mọi thứ khác.

## 6. Dọn dẹp (anh tự chạy; Claude không xóa file, CLAUDE.md rule 5)

1. Workspace (tool có sẵn, đã dry-run: **47,7 GB**, gồm 29,2 GB cache frame colorist sẽ tự dựng lại, 17,4 GB still QC
   cũ, 193 log/script một lần):
   `.venv\Scripts\python.exe .work\tools\cleanup_workspace.py --apply`
2. Rác do audit/benchmark để lại (PowerShell, kiểm tra trước khi chạy):
   ```powershell
   Remove-Item -LiteralPath 'D:\perf_audit' -Recurse                        # 19 GB copy + 57 proxy của benchmark
   Remove-Item -LiteralPath 'C:\Users\ADMIN\Claude_editor\.work\audit\report_static.md'
   Get-ChildItem 'C:\Users\ADMIN\Claude_editor\.work\audit\out' -Directory -Filter 'frames_*' | Remove-Item -Recurse
   ```
   Giữ lại: `.work/audit/*.py` (instrumentation, Phase 5 dùng lại), `.work/audit/out/*.jsonl|csv|json` (baseline).
3. 5 file của bài kiểm tra relink trong `D:\MediaCache` (pin `cache_check`): `python -m dvr_cowork.media_cache status`
   liệt kê chúng kèm lệnh xóa.
4. Resolve: 8 project test `perf_audit_A` … `perf_audit_H` (Project Manager → Delete). Tôi không xóa project vì đó là
   thao tác phá hủy (rule 2).
