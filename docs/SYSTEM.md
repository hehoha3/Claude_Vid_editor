# Hệ thống Claude Video Editor: bên trong hoạt động thế nào

Cài đặt và dùng hằng ngày: [README](../README.md). Phần "Đọc trước" ngay dưới viết cho mọi người. Từ mục 1 trở đi
dành cho người muốn hiểu sâu hoặc sửa hệ thống.

## Đọc trước: hệ thống giống một đoàn làm phim nhỏ

Hãy hình dung một đoàn làm phim nhỏ, ai cũng có việc riêng:

| Trong đoàn phim | Trong hệ thống | Làm gì |
|---|---|---|
| **Đạo diễn** | Bạn | Chọn đề tài, tạo giọng đọc và clip AI, duyệt bản dựng |
| **Biên kịch + dựng phim chính** | Claude | Viết kịch bản, quyết định shot nào kể chuyện gì, nhận xét, sửa theo lời bạn |
| **Thợ phụ làm việc tay chân** | Các "script" Python trong thư mục `dvr_cowork` và `.claude\skills` | Đo giọng đọc, chấm điểm hàng nghìn clip, đặt lên timeline, chỉnh màu, xuất phim. Chạy rất nhanh, chỉ báo lại vài dòng |
| **Thủ kho** | Thư mục `.work\library` | Sổ ghi mọi clip trong kho: con gì, đang làm gì, ánh sáng ra sao. Mỗi clip chỉ cần "xem" một lần |
| **Người ghi chép** | Thư mục `.work\knowledge` | Nhớ các quyết định, quy tắc bạn đã dặn, video nào đang ở bước nào |
| **Phòng dựng** | DaVinci Resolve | Nơi phim thật sự được ghép lại. Claude điều khiển Resolve qua "cửa sau" (scripting), không bấm chuột thay bạn |
| **Trợ lý xem hình** | Gemini | Soi still (`frames --gemini`), chỉ dòng code cần đọc |
| **Nghiên cứu SEO** | YouTube Data API | Tìm video đang hot, mẫu tiêu đề / tags nhiều view → `SEO.md` |

**Vì sao làm vậy?** Claude giỏi suy nghĩ nhưng mỗi chữ nó đọc đều tốn tiền. Vì thế việc lặp lại, máy móc giao cho
script; Claude chỉ đọc bản tóm tắt ngắn rồi ra quyết định. Kết quả là nhanh, rẻ, và Claude không phải xem lại từng
clip mỗi lần dựng.

**Loại video = nguồn hình × thể loại kể (user 2026-12-16; full-AI đã bỏ 2026-12-15), từ 25 phút, cùng một con đường:**

| | Thể loại 1 (mặc định): kể chuyện, có xung đột | Thể loại 2: phim tài liệu |
|---|---|---|
| **`f`** chỉ footage thật | `f1` | `f2` |
| **`fa`** footage + AI | `fa1` | `fa2` |

| Công cụ (`vtypes.GENS`) | Seedance (tối đa 66 s) | Muse |
|---|---|---|
| `fa1`, `fa2` (như nhau, 2026-12-20) | Intro: >= 90 % shot là AI highlight của Story 1 (còn dư thì tiết kiệm); clip hợp thì dùng lại ở slot THIẾU của Story 1 | Tối đa 42 slot THIẾU / WEAK 3-8 s có lời narrator ở Story 1 + các shot intro mà 66 s Seedance không đủ |
| `f1`, `f2` | Không | Không |

Thể loại quyết định cách viết, intro, độ dài shot, nhạc, SFX, cách nối cảnh V1; nguồn quyết định clip AI, prompt, lấp hết
slot ngay. Tên cũ `f_` / `fa_` / không tiền tố = thể loại 1.
- kịch bản → giọng đọc → Claude tìm footage trong kho cho từng câu → `fa1` / `fa2`: chỗ nào không có thì viết câu
  lệnh để bạn tạo clip AI (tối đa 20 % thời lượng hình; `fa1` / `fa2`: Seedance trong intro + tối đa 42 clip Muse ở story 1); `f1` / `f2`: lấp bằng footage thay thế
  → chỉnh màu → xuất phim.

**Những gì an toàn tuyệt đối:** ổ `Z:` (kho chung) chỉ đọc; Claude không tự xoá file nào; trước khi sửa lớn luôn có
bản sao lưu timeline; thư mục `_pushed` không ai đụng vào.

**Mọi thứ chạy qua một lệnh duy nhất**: `.\dvr.cmd ...` (hoặc `.venv\Scripts\python.exe -m dvr_cowork ...`). Bạn
hầu như không cần gõ nó: Claude tự gọi.

## 1. Bức tranh tổng thể

```
 Bạn (chat tiếng Việt, gọi từng bước)
   │
   ▼
 Claude Code ──luôn nạp──► CLAUDE.md (12 luật) + memory cá nhân + handoff (trạng thái dở dang)
   │
   ├─ skill ──► .claude/skills/<skill>/SKILL.md (+ references/, chỉ nạp khi dùng)
   ├─ subagent ──► .claude/agents/tagger.md (Sonnet nhìn ảnh để tag footage, chỉ Read + Write)
   │
   └─ script Python ──► làm việc nặng, in vài dòng tóm tắt
          ├─► DaVinci Resolve (Scripting API): timeline, media pool, marker, grade, render
          ├─► thư viện: Z:\ (footage thật, nhạc, SFX: chỉ đọc), D:\AI_video (clip AI)
          ├─► .work/ (index + tag, cache, beat sheet, spec, plan, ledger, memory)
          ├─► Gemini API (rẻ, chỉ đọc; dvr_cowork/gemini.py + gemini_bridge.py): `locate` (chỉ ra dòng code cần đọc);
          │     `vision` (`frames --gemini`: OK / FLAG từng still, Claude chỉ xem ảnh bị FLAG + ảnh đối chứng); Claude duyệt
          │     (prompt shot thiếu: Claude tự viết, 2026-11-02; VI của Timestamp: Claude tự viết, 2026-11-05)
          ├─► YouTube Data API (chỉ đọc): tìm trend (title, từ khoá, tags nhiều view)
          └─► PostgreSQL dvr_library (tuỳ chọn: bản sao để truy vấn)
```

**Năm nguyên tắc**
1. **Truyện trước, footage sau.** Hiểu phim → story → beat → chuỗi shot → mới tìm clip. Giới tính, tuổi, kết cục và
   điều screenplay cấm là luật cứng; không có clip đúng thì báo THIẾU, không lấp bằng clip sai truyện.
2. **Claude phán đoán, script làm phần máy móc.** Claude viết beat sheet (cảm xúc, nội dung shot); script chia độ dài
   shot, đặt nhạc/SFX theo luật dựng, chấm điểm hàng nghìn clip, đặt lên timeline. Claude chỉ đọc vài dòng tóm tắt.
3. **Mọi clip được "nhìn" một lần.** Tag-source lưu những gì thấy trong clip thành tag. Lúc dựng không xem lại video,
   không nghe audio.
4. **Mỗi bước có cổng duyệt.** Claude dừng sau mỗi bước; việc phá huỷ phải có "yes". Lệnh gộp nhiều bước (mục 5):
   `/doc-edit after-gen-vid` (clip `shots\` → lấp V1 → màu), `/doc-edit done` (render + SEO.md). Câu ghép nhiều
   skill / bước khác (bỏ 2026-12-24) không chạy bước nào: Claude hỏi lại bước đơn.
5. **Không mất dữ liệu.** Backup timeline trước khi đổi lớn, `Z:` chỉ đọc, Claude không tự xoá file.

## 2. Bản đồ thư mục

| Đường dẫn | Chứa gì | Git? |
|---|---|---|
| `CLAUDE.md` | Luật làm việc của Claude (nạp mọi phiên) | có |
| `.claude/skills/` | 15 skill: `SKILL.md` + `references/` + `scripts/` | có |
| `.claude/agents/tagger.md` | Subagent tag footage (Sonnet, chỉ Read + Write) | có |
| `.claude/commands/` | Lệnh nhanh `/project-status`, `/review-frame`, `/sync-vo` | có |
| `.claude/settings.json` | Quyền chung (hỏi trước `place.py`, `--replace`, `grade.py apply`...; cấm SendKeys) + hook in handoff | có |
| `.claude/settings.local.json` | Quyền riêng từng người | không |
| `dvr_cowork/` | Engine Python duy nhất, một CLI `python -m dvr_cowork` (`.\dvr.cmd`): kết nối Resolve, vo-sync, `info/at/find/offline/frames/backups`, `backup_timeline`; `jobs.py` (trạng thái từng video, khoá ghi Resolve), `profile.py` (loại + vùng của video), `prompt_rules.py` (luật prompt chung), `youtube.py` (login / remove / channels, chỉ đọc, không upload), `seo.py` (SEO.md mọi loại), `vtypes.py` (loại, vùng, số story, độ dài shot `SHOT`, `shots\`), `core.py` (helper chung: Stop, JSON, ffprobe) | có |
| `config/profiles/` | Profile có phiên bản: `footage.v1`, `footage_ai.v1`, `footage_ai_long.v1` / `v2`, `ocean_long.v1` (tắt). Loại / vùng / số story: `dvr_cowork/vtypes.py` | có |
| `.secrets/youtube/` | `client_secret.json`, `channels.json` (Chann_N → channel ID), `tokens/` | không |
| `.work/automation/jobs.sqlite3` | Trạng thái video, quyết định Case 1 / 2, log ghi Resolve (SQLite, tự tạo) | không |
| `.work/gemini/`, `.work/youtube_research/` | Cache + log token Gemini; kết quả tìm trend YouTube (7 ngày) | không |
| `C:\ProgramData\...\Support\LUT\Amazona\` | 7 LUT AMZ, máy mới tự tạo: `python .claude/skills/colorist/scripts/make_luts.py` | không |
| `config.toml` | Đường dẫn, workspace, thông số Whisper / vo-sync | có |
| `dvr_cowork/tests/` | Test chung: duration, pacing, profile, YouTube, shared lock, media cache, story start (mock Resolve); script của skill có `--selftest` riêng | có |
| `.work/library/` | Index thư viện + tag + cache YOLO / màu nền của team | không, gói team (mục 11) |
| `.work/tools/` | `memory_gateway.py`, `library_db.py` (PostgreSQL), `cleanup_workspace.py`, `team_data.py` | có |
| `.work/knowledge/` | Ghi chú memory dự án (Markdown, mở bằng Obsidian) | không, gói team |
| `.work/memory/knowledge.db` | Chỉ mục tìm kiếm của ghi chú (tự dựng lại) | không |
| `.work/doc_edit/<video>/` | `brief.md`, `brief_s1.md` (intro + story 1, cho bước prompt), `beats_parts/`, `spec.txt`, `plan.json`, `plan_stdout.txt` | không |
| `.work/doc_edit/ledgers/` | Ledger clip đã dùng, mỗi kênh một file | không, gói team |
| `.work/doc_edit/caption_emb_e5small.npz`, `loudness.json` | Cache vector caption, LUFS đã đo | không |
| `.work/<video>_mp3/plan.json` | Kết quả vo-sync: điểm bắt đầu giọng từng câu | không |
| `.work/tag_source/` | Contact sheet (`sheets/`), batch tag `batch_NN.json` + `_result.json` | không |
| `.work/grade/`, `.work/hide_logo/`, `.work/process_ai_video/` | Plan màu + cache frame; registry logo; log xử lý clip AI | không |
| `.work/scripts/` | Script dùng một lần (dọn bằng `cleanup_workspace.py`) | không |
| `.models/` | Model Whisper, YOLO, e5 (tự tải lần đầu) | không |
| `input/` | Tài liệu riêng của bạn (kế hoạch, mẫu) | không |

**Ổ đĩa và vùng (region).** Mỗi video thuộc một vùng; plan, fill và prompt chỉ dùng footage của vùng đó:

| Root (tên trong code) | Đường dẫn | Loại | Vùng |
|---|---|---|---|
| `video` | `Z:\Unseen\Amazona\video` | footage thật | amazon |
| `ai` | `D:\AI_video` (`_check` = clip mới chưa xếp, `_nologo` = bản đã xoá logo) | AI | amazon |
| `africa_video` | `Z:\Unseen\Động vật\AAA Trên cạn` (thư mục theo loài, tiếng Việt) | footage thật | africa |
| `africa_ai` | `...\AAA Trên cạn\AI_copyright` | AI | africa |
| `africa_ai_check` | `D:\AI_video\_africa` (`_check` = clip mới) | AI | africa |
| `savannah` | `Z:\Unseen\savannah` | cảnh đồng cỏ | africa |
| `frozen_video` | `Z:\AI Document` (thư mục theo loài, tiếng Anh; footage thật dù tên là "AI") | footage thật | frozen |
| `frozen_ai_check` | `D:\AI_video\_frozen` (`_check` = clip mới, `organize.py --frozen` xếp theo loài) | AI | frozen |
| `audio`, `sfx`, `audio_lib` | `Z:\Unseen\Amazona\audio`, `Z:\Unseen\SFX`, `D:\Audio_lib` (Epidemic / Suno, nhạc theo mood; Epidemic chỉ Chann_2 / 4; thay `Z:\Unseen\Sound` từ 2026-11-04) | âm thanh | chung |

Thư mục kênh: `D:\Chann_<n>_<tên>\<f|fa>_<vùng>_DDMMYY_N\` với `audios\` (đầu vào), `shots\` (clip AI một lần của
video, tên = `shot_id` `c<N>v<K>_<n>`), `thumb\`, `Done_<video>.mp4`; `_done\` (video xong),
`_pushed\` (của bạn, Claude không đụng). Clip quét từ phone (dọc) không bao giờ được plan (`scan_source` gắn `vertical`).

## 3. Dữ liệu trông ra sao

**Một clip trong index** (`.work/library/<root>_library.json`, khoá = hash nội dung nên đổi tên/chuyển file vẫn giữ tag):

```json
"path": "Hươu cao cổ\\adult-giraffe-eating-...mp4", "width": 3840, "height": 2160, "fps": 30.0, "duration": 15.0,
"subject": "giraffe", "source": "real",
"tags": {"species": ["giraffe"], "action": ["eat"], "phase": ["eat","eat","eat","eat"], "sex": "unknown",
         "age": "unknown", "outcome": "none", "count": "one", "shot_size": "medium", "angle": "eye",
         "camera": "static", "light": "golden", "setting": ["savanna"], "mood": "calm", "direction": "left",
         "issues": [], "good": [1,2,3,4], "best": [0.45, 14.55], "sure": true, "v": 2,
         "caption": "Giraffe browses leaves from a green acacia bush on golden savanna, medium shot"}
```
`phase` = hành động ở 4 frame của contact sheet (15/40/65/90 %), để plan cắt đúng đoạn có hành động; `best` = đoạn dùng
được; `issues` = morph, blur, logo...; `outcome` = none / miss / catch / kill.

**Bản đọc phim** (`brief.md`, do `story.py brief` tạo): screenplay nguyên văn, dòng narrator của mỗi beat được thay
bằng các câu đã đánh số và có thời gian:
```
**004 · 01:30.6–02:00.6** — Earlier light: wide Liuwa plain, scattered rain pools and a wildebeest carcass...
*Character lock:* H1 adult spotted hyenas (sex undetermined), L1/L2 adult females...
  12 01:30.6 4.1s vo2.6 | The plain is wet after the first rains.
```
`4.1s` = khoảng của câu tới câu sau, `vo2.6` = giọng đọc dài 2.6 s (phần còn lại là khoảng lặng có thể cho hình tự
kể). Character lock chỉ in khi đổi. Phần sau là Visual Edit Plan, bỏ bảng beat vì trùng screenplay.

**Beat sheet** (`beats_parts/01.txt`..., Claude viết):
```
# REGION africa
# CAST [L] sp=lion sex=female            <- mọi dòng bắt đầu bằng [L] tự có token này
# STORY 1 @16 no=river,crocodile          <- @16 = thời điểm câu 16
>> 1-15 raw                               <- intro: dòng spec viết tay
>> 16-18 calm A3=wind,insects             <- câu 16-18, cảm xúc, âm thanh nền
[L] Sư tử cái nằm trong bóng cỏ | sp=lion act=rest size=close_up
[Z] Đàn ngựa vằn gặm cỏ phía xa | sp=zebra size=wide count=many
~ Cỏ lay trong gió | real | sp=none size=wide          <- shot phụ, chỉ vào khoảng lặng
>> 19-20 build
>> 21 strike
21: [L] Sư tử cái bật khỏi cỏ | real | act=attack size=medium
```

**Spec** (`spec.txt`, do `story.py expand` sinh; video cũ viết tay): mỗi câu `## n`, mỗi shot một dòng
`độ dài | shot cần (tiếng Việt) | real/ai/any/GFX | bộ lọc | âm thanh`:
```
## 21
# TURN
* | [L] Sư tử cái bật khỏi cỏ | real | act=attack size=medium sp=lion sex=female | A8=hit
1.6 | [L] Sư tử cái bật khỏi cỏ | real | act=attack size=medium sp=lion sex=female |
```

**Một slot trong plan.json** (`.work/doc_edit/<video>/plan.json`, không bao giờ sửa tay):
```json
{"slot": 1, "line": 1, "start": 0.0, "dur": 1.71, "need": "[CP] Capybara lao xuống mép sông", "src": "any",
 "filter": {"sp": ["capybara"], "act": ["run","swim"], "size": ["medium"], "no": ["caiman"]},
 "status": "OK", "path": "D:\\AI_video\\capybara\\...mp4", "intro": true, "vo": true, "rej": {"resting": 18},
 "audio": [{"track": 6, "kw": ["footsteps"], "status": "OK", "path": "Z:\\Unseen\\SFX\\shared_footsteps_walk_grass_01.mp3"},
           {"track": 7, "kw": ["epic"], "span": 79.1, "status": "OK", "path": "D:\\Audio_lib\\music\\DonDap_KichTinh\\..."}]}
```
`rej` = bao nhiêu clip đúng loài bị từ chối vì sai truyện (đang nằm nghỉ, sai giới tính, có cảnh giết...).
`<video>\plan.md` là bảng dễ đọc của cùng dữ liệu cho bạn duyệt.

**Ledger** (`.work/doc_edit/ledgers/<kênh>.json`): `{"workspace": ..., "videos": [{"video": "africa_3", "checked":
"2026-10-24", "clips": [<hash>...], "open_clips": [...]}, ...]}`, video mới nhất đứng đầu.

## 4. Thư viện: quét, tag, đo

1. **scan-source** (`scan_source.py`): duyệt các root, tính hash nội dung, đọc kích thước/fps/độ dài → index. Clip đổi
   tên/chuyển chỗ giữ nguyên tag; báo "moved N", "new N".
2. **tag-source** (`tag_source.py prepare` → agent `tagger` → `apply`): mỗi clip một contact sheet 2x2 (960x540) ở
   `.work/tag_source/sheets/`; 20 clip một batch; mỗi agent Sonnet làm 4 batch, mở ảnh song song, ghi
   `batch_NN_result.json`; `apply` kiểm tra từ vựng rồi gộp vào index. Clip phong cảnh (không con vật) được điền story
   field không cần nhìn. `--retag action,sex,age,outcome,phase` bổ sung trường mới cho clip đã tag. Africa tag theo
   loài khi phim cần (`--subject lion --sample 60`).
3. **YOLO** (`yolo.py`, GPU, 0 token): đo con vật nằm ở đâu, chiếm bao nhiêu khung → cache `.work/library/yolo.json`.
   Plan chỉ cắt đoạn có con vật, và biết cỡ cảnh thật. Africa (4K trên NAS, chậm) chỉ dùng cache.
4. **Màu nền** (`look.json`): tỉ lệ xanh của nền từ contact sheet, để giữ cảnh khô / xanh liền mạch (`# LOOK`).
5. **organize.py** (`--africa` / `--frozen` cho kho của vùng đó): clip AI mới ở `_check` được đặt tên
   `<loài>_<từ khoá>-<cỡ>.mp4` và chuyển vào thư mục loài; clip lỗi (morph, logo...) ở lại `_check`. Clip trong
   `<video>\shots` không bao giờ được tag / xếp kho.

## 5. Luồng một video

```
audios/ (screenplay + timestamp EN/VI + mp3/1..n)
  │ A (nền)  vo-sync: đo điểm bắt đầu giọng từng file → A2 (mỗi câu một item) + subtitles_vi.srt → Subtitle 1
  │ B (chính)
  │   story.py brief ──► brief.md ──► Claude đọc 1 lần (+ edit-grammar.md)
  │   Claude viết beat sheet (bible, HOOK, CAST, cảm xúc + shot từng beat)
  │   story.py expand ──► spec.txt
  │   plan.py ──► plan.json + plan.md (+ 25 dòng tóm tắt)      ◄─ sửa beat, expand, plan lại
  │     (phần sau story 1: slot THIẾU tự lấp bằng clip thay thế ngay mỗi lần plan, marker cyan)
  ▼
 intro.py tự chọn nhạc intro + cú impact → plan.py lại (cắt intro theo nhịp)
  │ missing.py ──► missing-prompt.txt (Muse: tối đa 42 slot story 1 + shot intro Seedance không đủ) + seedance-prompt.txt (Seedance: intro); Claude viết tay, không prompt WEAK;
  │                 shot_id = c<N>v<K>_<n> = tên file clip; clip dài = slot + 1 s)
  │ place.py: backup → intro + thân phim cùng lúc (V1 + A3-A9 + marker; 0:00 đen + A9 impact, shot mở đầu vào đúng cú hit;
  │           A7 sau intro = nhạc nền -36 LUFS)
  │ ── PHASE 1 dừng: chờ Case 1 (bạn tạo clip AI vào <video>\shots) hoặc Case 2 (lấp bằng footage)
  │ bạn tạo clip AI → logo / delogo
  │ PHASE 2 Case 1 `/doc-edit after-gen-vid` = after_gen.py finish (check shots\ → plan --sub-broad → place --fill →
  │         gen_swap → gaps → fill-report → light.py) | Case 2 / f1 / f2: `/doc-edit fill-THIEU` (hoặc fallback-species)
  │         (clip để dùng lại cho nhiều video: _check → `/doc-edit ingest --fill`)
  │ ── dừng: frame check (`frames --stats --gemini`), bạn xem timeline; reframe · audio-expert nếu cần
  ▼
 PHASE 3 `/doc-edit done`: license → ledger
         → render Done_<video>.mp4 (preset "main_preset", tắt phụ đề). Resolve vẫn mở; bạn tự
         chuyển thư mục vào _done
   Song song (không cần Resolve): seo.py: spec.txt (# FILM, # BIBLE, # CAST) + YouTube search (video dài nhiều view
           90 ngày) → Claude viết seo_draft.json (hoặc `--gemini`) → `youtube seo --write` =
           <video>\SEO.md: 3 title, dạng "WILD <VÙNG> | ... | Wildlife Documentary" + description
           (chapters, ghi rõ có AI) + tags (≤ 500 ký tự) = xong video
```
Luồng trên là **footage / footage+AI** (`f1` / `f2` bỏ qua missing.py và Case 1: plan.py không dùng clip AI). Trạng thái từng video (`.\dvr.cmd jobs status`) nằm trong `.work/automation/jobs.sqlite3`: Python tự ghi,
Claude chỉ đọc vài dòng. Mỗi lúc chỉ một script được ghi vào Resolve (khoá), hai kênh chạy lần lượt.

### 5.1 story.py: từ truyện ra spec

`brief` gom ba file đầu vào thành một bản đọc (africa_4: 74 KB thay vì 183 KB). `expand` biến các luật dựng có thể
máy móc hoá thành code, theo cảm xúc của từng beat:

| Cảm xúc | Độ dài shot trung bình (đầu → cuối beat) | Nhạc A7 khi đổi cảm xúc | Thêm |
|---|---|---|---|
| `calm` | 4.5 s | calm | shot phụ trong khoảng lặng |
| `wonder` | 5.0 → 4.5 s | wonder | shot phụ |
| `observe` (kể bình thường) | 3.6 → 3.2 s | neutral | shot phụ |
| `build` | 3.4 → 1.8 s, ngắn dần | tense | riser nếu sau đó là strike |
| `tense` | 3.0 → 2.4 s | tense | |
| `chase` | 1.9 → 1.4 s, ngắn dần | chase | |
| `strike` | 1.6 → 1.4 s | tắt nhạc ở shot trước | hit + `# TURN` |
| `release` | 5.5 → 3.5 s, shot đầu dài nhất | calm | shot phụ |
| `sad` | 5.0 → 4.5 s | calm | shot phụ |

Ngoài ra: độ dài không đều (không bao giờ như máy đếm nhịp), `*` đặt vào shot dài nhất; shot phụ chỉ trong khoảng lặng
≥ 3 s của beat yên, không hai shot phụ liền nhau, ≤ 22 % thời lượng; token viết tay luôn thắng.
Độ dài trong bảng là thang 1.2–6 s (`story.py EMO_RANGE`), quy ra khoảng của từng slot: mọi phim (2026-12-20,
`vtypes.SHOT` / `INTRO_SHOT`) thân phim 3–12 s (plan.py lỗi < 2 / > 15 s), intro 1.5–6 s (lỗi < 1 / > 8 s). Visual Edit
Plan: intro 1.5–6 s (`long` ≤ 8 s), sau intro 3–12 s (`long` ≤ 15 s).
A6 dày ở cả hai loại (2026-12-15): `expand` đặt âm thanh tự nhiên lên hầu hết shot có con vật, cách nhau ≥ 4 s (cùng
tiếng lặp lại ≥ 8 s sau), chỉ thứ micro ở đó nghe được: tiếng kêu (`act=call` → file tiếng của loài) ở mọi khoảng cách;
foley (bước chân, ăn, uống, thở, sột soạt) chỉ close_up / medium; wide chỉ khi chạy (đàn / bước chân); aerial không có.
`frozen` giữ luật riêng (mục 5.2 ý 8); SFX thiết kế (2026-12-20) chỉ riser → impact ở 0:00 và hit / riser ở cú vồ (thể loại 1), không whoosh tự động. Benchmark africa_3 (cùng footage):
shot ≤ 2 s 0 % → 30 %, `# TURN` 0 → 11, SFX 5 → 27, âm thanh tự nhiên 6 → 70.

### 5.2 plan.py: chọn clip thế nào

1. **Lọc cứng**: đúng vùng, đúng loài (`sp=`), ngày/đêm, `no=` (kể cả `no=` của cả story), không cảnh ôn đới / sở thú
   / máu, không clip quay dọc. Biome: phim `frozen` là `mountain` hoặc `polar` (`# BIOME`); phim núi loại biển, băng
   trôi, loài vùng cực và đồ của người. Clip AI tối đa 20 % thời lượng hình, `fa1` / `fa2` trong intro (Seedance, rồi Muse) + tối đa 42 slot của story 1 (Muse); phim `f1` / `f2` không có clip AI.
   **Ledger**: intro + story 1 giữ đủ luật (clip của 6 video gần nhất cùng kênh cấm trước 15:00, clip 0:00-15:00 của 9
   video gần nhất cấm trước 30:00, clip intro của kênh trong 7 ngày không vào intro); từ story 2 footage thật của ledger
   dùng lại được, tối đa 2 slot / clip, bị trừ điểm; clip AI không bao giờ. Clip `<video>\shots` chỉ vào đúng slot của
   `shot_id` của nó.
2. **Sự thật của truyện** (`hard()`): sai `sex=` / `age=` → loại; không thấy giới tính → tối đa WEAK, marker "kiểm tra";
   dòng săn/đuổi không nhận clip chỉ nằm nghỉ; clip có con mồi bị bắt/giết chỉ dùng khi dòng có `out=kill`.
3. **Chấm điểm tag**: hành động (nặng nhất, theo `phase` từng frame), bối cảnh, cỡ cảnh, ánh sáng, mood, góc máy, hướng
   màn hình, `kw=`; trừ điểm clip lỗi. OK ≥ 0.6, WEAK ≥ 0.35, dưới đó THIẾU.
4. **Phân định** clip cùng mức bằng ngữ nghĩa: câu "shot cần" (tiếng Việt) so với caption (tiếng Anh) bằng e5.
5. **Dùng lại trong một video**: một clip tối đa 6 slot, cách nhau ≥ 90 s, ưu tiên đoạn khác của clip; cùng frame tối
   đa 3 lần, cách ≥ 5 phút. Shot dài hơn mọi clip → 2-3 clip (⧉).
6. **YOLO**: chỉ lấy đoạn có con vật trong khung; **vary**: tốc độ gốc frame-exact, slow-mo thật cho shot tĩnh dài,
   punch-in trên nguồn 4K.
7. **Intro** (`vtypes.INTRO`, theo thể loại). Thể loại 2 (user 2026-12-16): intro docs 80-100 s, shot 3-8 s theo lời narrator, tốc độ thật,
   loài của mọi chương, mở đầu theo một cảm xúc (docs-craft.md "Intro"), không highlight / bám beat / landscape kết; nhạc bí ẩn / trống bộ lạc nhẹ (`music\BiAn_KhamPha`, `music\HoangDa_ThoDan`), không impact. Nhạc thân phim thể loại 2: chỉ nhạc nhẹ; đoạn căng / rượt đuổi dùng trống bộ lạc nhẹ (`HoangDa_ThoDan`), không dùng DonDap / RinhRap.
   Thể loại 1 (30-75 s, user 2026-12-14): shot con vật ở intro lấy frame khác (không chồng) của shot Story 1 cùng loài
   (136-150 %), Story 1 ≥ 90 % số shot hình (`ceil(0.9 × N)`), story khác ≤ 10 % chỉ là hình tương đồng (`duyệt`);
   plan.py báo `intro sources Story 1: X/Y`; cắt theo hit/bar của nhạc intro; 4 s cuối intro là phong cảnh fade.
8. **Âm thanh**: từ khoá khớp tên file. SFX / âm thanh tự nhiên không bao giờ thay bằng thứ gần giống (thiếu → audio
   THIẾU); tiếng loài vật chỉ từ chính loài hoặc họ hàng; tiếng nước chỉ khi hình có nước. Nhạc: bài hợp nhất, không xét
   số lần đã dùng: khớp nhiều từ mood nhất, rồi phủ hết đoạn, rồi độ dài sát đoạn nhất; không hai cue liền nhau
   cùng một bài. Phim `frozen`: A6 chỉ có gió, chim hót ở vài chỗ yên, ban ngày, cách nhau ≥ 120 s.

### 5.3 Track của timeline video (channN_vidK)

Mỗi video **một timeline `channN_vidK`** trong `Chann_N/7. Timeline` của project ngày `vid_DDMMYY` (user 2026-11-06, bỏ "Edit"; + backup `<timeline>_bak_*`, giữ 3 cái mới nhất). A1 footage /
footage+AI: tiếng của clip AI (-12 dB, mọi độ dài phim, `place.a1_ok`; video đặt trước 2026-11-05 giữ A1 cũ)
· A2 narrator (mỗi câu một item) · A3/A4 nền ambience (luân phiên, crossfade 4 s) · A5 lớp môi trường thứ ba
/ chim / crossfade nhạc · A6 âm thanh tự nhiên · A7 nhạc (sau intro là nền -36 LUFS, footage types) · A8 SFX tự nhiên ·
A9 SFX thiết kế (ở 0:00 = riser → impact trước intro, từ 2026-11-06). Subtitle 1 = phụ đề tiếng Việt. Marker: đỏ THIẾU (ghi chú = shot cần), vàng WEAK, xanh
GFX (xanh ở 0:00 = màn đen tới cú impact). Bin video theo hành động: `1. Other_roll`, `2. Attack_roll`,
`3. Run_roll`; `4. AI_roll/vidK` = mọi clip AI / generated của video K (user 2026-12-17; plan.py chỉ ưu tiên clip bạn tự bỏ vào,
không ưu tiên clip place.py tự đưa vào: `open_placed.txt`); mọi nhạc / âm thanh trong `5. Audio/...` (cả nhạc intro); phụ đề `6. Graphics/sub-title`; timeline trong `7. Timeline`
(`.\dvr.cmd timelines` gom ngay).

### 5.3b Mở đầu 0:00 (phim footage / footage+AI từ 2026-11-06)

Thể loại 2 (user 2026-12-16): hình vào từ đen ngay 0:00, không impact, intro chạy thẳng vào chương 1, V1 Cross Dissolve ở mọi
cut, fade ra đen ở shot cuối. Thể loại 1: 0:00 → ~0:01 đen + A9 tiếng dây đàn rít lên → cú impact (`D:\Audio_lib\SXF\impact`, mỗi phim một file, hai phim cùng
ngày không trùng; intro.py chọn cùng lúc với nhạc, code `dvr_cowork/impact.py`); đúng cú hit: shot mở đầu (cảnh epic)
+ nhạc intro mạnh (A7); narrator từ 0:03.6; intro 30-75 s (user 2026-12-14) theo kịch bản (chỉ Story 1: câu hỏi, rồi lời cảm ơn / Like /
Đăng ký / comment ở cuối; phim cũ giữ intro của nó). Phim chưa có impact
(intro_music.json cũ) giữ shot mở đầu từ 0:00.

Số story / chương và độ dài từng phần: tự do theo nội dung ở cả hai thể loại (2026-12-20; `.\dvr.cmd profile stories
--minutes N` chỉ cho ngân sách). Thể loại 2 không dùng SFX thiết kế; phim >= 25 phút, thời lượng thật trong khoảng N × 1 đến N × 1.5 (`dvr_cowork/duration.py`).

## 6. Memory: Claude nhớ bằng gì

| Lớp | Ở đâu | Nạp khi nào | Chứa gì |
|---|---|---|---|
| Luật | `CLAUDE.md` | Mọi phiên | An toàn, track, công cụ (chung cả team) |
| Memory cá nhân | `~/.claude/projects/.../memory/` | Mọi phiên (mục lục `MEMORY.md`) | Sở thích và cách làm của từng người |
| Memory dự án (gateway) | `.work/knowledge/` | Khi cần tìm; handoff in lúc mở phiên | Quyết định, sự cố, quy trình, trạng thái video |
| Kiến thức nghề | `SKILL.md` + `references/` | Khi dùng skill | Ngữ pháp dựng, màu, âm thanh |

Gateway có 4 thư mục: `decisions/` (đã chốt + lý do), `incidents/` (sự cố + cách tránh), `workflows/` (quy trình),
`handoffs/` (`current.md` = đang dở gì, < 6 KB; `archive_YYYY-MM_partN.md` = lịch sử, mỗi phần < 40 KB). Tìm kiếm lai: từ khoá (SQLite FTS5) + ý nghĩa
(vector `multilingual-e5-small` trong `sqlite-vec`), gộp RRF; hỏi tiếng Việt tìm được ghi chú tiếng Anh.

```
memory_gateway.py search "logo bị bóng" --limit 3     → tối đa 3 dòng: [đường dẫn] tiêu đề | đoạn trích
memory_gateway.py save --type decisions --title .. --text ..    (chỉ điều bạn đã xác nhận)
memory_gateway.py startup | index | doctor | selftest
```
Xem: mở thư mục `.work\knowledge` bằng Obsidian (dữ liệu thật), hoặc `knowledge.db` bằng DB Browser for SQLite (chỉ
mục, chế độ Read Only; bảng vector cần extension nên bỏ qua).

## 7. PostgreSQL: bản sao để truy vấn

`library_db.py sync` xoá và chép lại toàn bộ từ JSON (vài giây); JSON luôn là dữ liệu gốc. Kết nối: biến `LIBRARY_DB`,
mật khẩu chỉ ở `%APPDATA%\postgresql\pgpass.conf`.

| Bảng | Một dòng là |
|---|---|
| `clips(root, id, source, path, subject, duration, width, height, fps, tags jsonb)` | một clip video + tag (index GIN trên tags) |
| `usage(workspace, video, rank, clip_id, timeline)` | clip đã dùng trong một video (rank 0 = video mới nhất của kênh) |
| `slots(video, region, slot, line, start, dur, tag, need, species, filter, status, clip_id, path, source, intro, vo, rej)` | một shot trong plan.json của mọi video |
| `slot_audio(video, slot, start, track, kw, status, path)` | một cue âm thanh A3-A9 trong plan |
| `audio(root, id, path, category, duration, sample_rate, channels, title_hint, lufs, blocked)` | một file âm thanh |

Ví dụ: `SELECT count(*) FROM clips WHERE tags->'species' ? 'lion' AND tags->>'sex' = 'female' AND tags->'action' ? 'run'`;
`SELECT kw, count(*) FROM slot_audio WHERE status = 'THIEU' GROUP BY 1 ORDER BY 2 DESC`.

## 8. Các skill

| Skill | Làm gì | Script chính | Ghi vào |
|---|---|---|---|
| `doc-edit` | footage / footage+AI: narration → brief → beat sheet → plan → place; missing-prompts (fa1, fa2), logo, delogo, ingest, fill, fill-THIEU, fallback-species, after-gen-vid, color, reframe, status, done (render + SEO.md), seo | `story.py`, `plan.py`, `place.py`, `missing.py`, `after_gen.py`, `gen_swap.py`, `fallback_swap.py`, `ledger.py`, `reframe.py`, `yolo.py`, `beats.py` (nhịp nhạc), `state.py`, `bench_story_first.py` | Timeline `channN_vidK`, `.work/doc_edit/` |
| `create-doc-mov` | Người viết narration duy nhất: bốn file (Screenplay, transcript, Timestamp EN/VI, Visual Edit Plan) cho footage types; tạo folder video | `new_video.py`, `build_four_files.py` | `<video>\audios`, `.work/doc_edit/<video>/` |
| `research-youtube` | top / rising / competitors / outliers / pack (create-doc-mov); một engine `dvr_cowork/youtube_research` (SQLite cache, quota theo bucket PT, policy guard derived metrics), `seo` dùng chung cache | `python -m dvr_cowork.youtube_research` | `.work/youtube_research/`, `config/research_youtube.toml` |
| `tag-source` | Agent tagger nhìn 4 frame/clip một lần → tag; xếp clip AI mới vào thư mục loài | `tag_source.py`, `organize.py` | `.work/library/` |
| `scan-source` | Cập nhật index sau khi thêm/đổi/xoá file | `scan_source.py` | `.work/library/` |
| `process-ai-video` | Làm clip AI trông như quay thật, cắt character sheet đầu clip; không `--location` = ghi đè tại chỗ (giữ tên) sau khi kiểm tra output; `--location DIR` = xử lý rồi phân loại / đặt tên vào DIR (`organize.py`), thiếu tag / không qua gate → `DIR\_check` (`needs tagging`) | `process_ai_video.py`, `organize.py` | Clip nguồn trong `D:\AI_video` hoặc `DIR` (không bao giờ `Z:`) |
| `hide-logo` | Xoá logo bằng MiniMax-Remover → `_nologo`, relink; ghi đè gốc khi xong video | `hide_logo.py`, `minimax_worker.py` | `D:\AI_video\_nologo`, Resolve |
| `colorist` | `/doc-edit color` = light pass (CDL nhẹ, màu tươi, cỏ vàng trong đoạn cỏ cháy); match/grade khi gọi tên | `light.py`, `match.py`, `grade.py`, `dry_preview.py` | Node 1 trong Resolve |
| `audio-expert` | Bản đồ âm thanh, chọn nhạc/SFX/âm tự nhiên, đặt A5-A9, rollback | `index.py`, `plan.py`, `execute.py` | A5-A9 |
| `thumbnail` | Hoàn thiện thumbnail bằng PhotoCraft (PSD, PNG, JPG 3840x2160); `--no-color` cho frozen | `thumb.py` | `<video>\thumb\` (ảnh trong folder video), else `D:\Thumbs\<tên>\` |
| `edit-craft` | Kiến thức dựng: nhịp, điểm cắt, J/L cut, xuất YouTube | — | — |
| `resolve-api` | Lưu ý khi viết script cho Resolve | — | — |
| `memory-find` / `memory-save` | Tìm / lưu memory dự án | `memory_gateway.py` | `.work/knowledge/` |
| `gemini-assist` | Ý kiến thứ hai từ Gemini (REST API, chỉ đọc, không tool, không web); key trong Windows Credential Manager. Tự được gọi bởi `frames --gemini` (vision QA) và Claude (`locate`: dòng code cần đọc), bạn không cần gõ `/gemini-assist` | `gemini_bridge.py` | `.work/gemini/` (cache, `usage.jsonl`) |

## 9. An toàn

- **CLAUDE.md**: "yes" trước mọi việc phá huỷ (gọi lệnh của một bước = đồng ý cho đúng thay đổi của bước đó); chỉ đổi
  đúng thứ được nói (một shot = thay một item, không plan/place lại); `Z:` chỉ đọc; không tự xoá file; không đụng
  `_pushed`; preflight trước mỗi việc; việc bị từ chối không thử lại y hệt.
- **`.claude/settings.json`**: luôn hỏi trước `place.py`, `--replace`, `grade.py apply`, `reframe --apply`, xoá
  clip/timeline; cấm gửi phím tắt.
- **Backup**: `<timeline>_bak_<loại>_<giờ>` (bin `7. Timeline`) trước vo-sync, place, reframe, màu, audio-expert. Khôi phục
  = mở lại backup (hỏi trước). Quá nhiều backup làm Resolve lag: `.\dvr.cmd backups --keep 3 --apply`.

## 10. Nhanh và rẻ: vì sao

| Kỹ thuật | Tiết kiệm |
|---|---|
| Tag mỗi clip một lần; clip phong cảnh điền story field không cần nhìn; agent tagger chỉ Read + Write, 4 batch/agent, mở ảnh song song | Phần tốn nhất (nhìn ảnh) chỉ trả một lần |
| `story.py brief`: một bản đọc ~40 % dung lượng ba file đầu vào | Token đọc kịch bản |
| Beat sheet thay vì viết tay ~1000 dòng spec | ~1/3 token viết, luật dựng áp đều tay |
| Script in tóm tắt; Claude không mở plan.json, audio, index | Token mỗi bước nhỏ |
| Skill và `references/` chỉ nạp khi dùng | Token mọi lượt thấp |
| Cache: Whisper, YOLO, vector caption, màu nền, LUFS, vector memory | Lần sau nhanh (plan ~20-60 s cho ~1000 shot) |
| PostgreSQL cho câu hỏi xuyên video | Một câu SQL thay vì script quét JSON |
| Preflight một lệnh; việc bị chặn không thử lại | Không mất lượt vô ích |
| SEO: Python lọc trend + dựng description, Claude viết ~1k token draft từ trend digest | Title / tags theo video nhiều view thật; ~300 / 10.000 quota YouTube mỗi ngày, cache 7 ngày |
| Dịch VI: Claude tự viết toàn bộ trong source (user 2026-11-05, không Gemini). Prompt: chỉ slot THIẾU của intro + story 1 (vài chục / phim thay vì ~375), Claude viết tay từng prompt; sau story 1 tự lấp bằng footage thay thế | Ít prompt hơn ~85 %, không cần generator |
| Gemini `locate` (file lớn: Gemini chỉ ra khoảng dòng, Claude chỉ Read đoạn đó) và `vision` (`frames --gemini`: Claude chỉ xem still bị FLAG + ảnh đối chứng) | Token đọc code và ảnh |
| Skill máy móc chạy `model: sonnet` (scan-source, tag-source, hide-logo, process-ai-video, thumbnail, research-youtube, /project-status, /sync-vo); skill cần phán đoán theo model của phiên | Rẻ hơn ở bước không cần suy luận |
| `after-gen-vid` một lệnh, `done` = render + SEO.md song song | Ít lượt gọi, ít thời gian chờ |
| Gemini không tag, không plan / fill: tag vẫn là Sonnet nhìn ảnh, plan / fill là Python có luật cứng | Không đổi chất lượng lấy vài token |

## 11. Dữ liệu của team: chia sẻ code, giữ riêng dữ liệu

Repo (git) chỉ chứa hệ thống: code, skill, tài liệu, dùng chung cho nhiều team. Dữ liệu làm việc của mỗi team nằm
trong `.work/` (trừ `.work/tools/`), `input/` và `.claude/settings.local.json`. Phần này không bao giờ lên git, và đi
trong team bằng một file zip:

```powershell
.venv\Scripts\python.exe .work\tools\team_data.py list                           # có gì, bao nhiêu MB
.venv\Scripts\python.exe .work\tools\team_data.py export D:\team_data_<ngày>.zip  # đóng gói + kiểm tra từng file
.venv\Scripts\python.exe .work\tools\team_data.py import <zip> [--overwrite]     # máy đồng đội: nhập vào repo
.venv\Scripts\python.exe .work\tools\team_data.py clean --pack <zip> [--apply]   # xoá dữ liệu team khỏi máy này
```
Những thứ dựng lại được thì không đóng gói: chỉ mục memory, contact sheet của batch đã tag, vector caption, cache frame
màu. Riêng sheet của batch **đang chờ tag** thì có trong gói, vì `prepare` không tạo lại chúng. `clean` từ chối chạy nếu
gói không chứa đủ mọi file với đúng kích thước. Sau `import`: `memory_gateway.py index`, rồi `library_db.py sync`
(PostgreSQL là bản sao, mỗi máy tự sync). Thư viện của team không nằm ở `Z:\Unseen`: sửa `ROOTS` trong
`scan_source.py` và `config.toml`.

## 12. Bảo trì và mở rộng

```powershell
.venv\Scripts\python.exe -m unittest discover -s dvr_cowork\tests -t .          # test chung: profile + loại video + YouTube, ~20 s
.venv\Scripts\python.exe -m dvr_cowork.youtube_research selftest                  # research-youtube, offline, <1 s
.venv\Scripts\python.exe -m dvr_cowork.vtypes                                     # loại / vùng / số story
.venv\Scripts\python.exe .claude\skills\doc-edit\scripts\plan.py --selftest          # mỗi script skill có --selftest
.venv\Scripts\python.exe .claude\skills\gemini-assist\scripts\test_gemini_bridge.py # bridge Gemini, offline
.venv\Scripts\python.exe .claude\skills\tag-source\scripts\tag_source.py audit       # tag cũ: dùng lại được bao nhiêu, thiếu gì (0 API, chỉ đọc)
.venv\Scripts\python.exe .claude\skills\tag-source\scripts\gemini_tag.py plan batch_NN  # tag bằng Gemini: dry run (request, token, quota)
.venv\Scripts\python.exe .claude\skills\tag-source\scripts\gemini_tag.py quota          # request tag hôm nay (ngày Pacific), route bị chặn
.venv\Scripts\python.exe .claude\skills\tag-source\scripts\tag_source.py undo batch_NN  # hoàn tác tag của một lần apply
.venv\Scripts\python.exe .work\tools\cleanup_workspace.py  # rác có thể xoá (dry run; --apply = xoá, bạn chạy)
.venv\Scripts\python.exe .claude\skills\doc-edit\scripts\plan.py <audios> --spec=<file> --out=<thư mục>   # thử spec khác, không đụng plan thật
.venv\Scripts\python.exe .claude\skills\doc-edit\scripts\bench_story_first.py <video>   # so luật chọn shot mới với plan cũ
```
- **Thêm footage**: `/scan-source` → `/tag-source`. Đổi tên/chuyển file ngoài pipeline làm clip "offline" trong
  project cũ (`.\dvr.cmd offline --relink`).
- **Thêm root / vùng**: `scan_source.py` `ROOTS` + `REGION`; vùng mới (và tên cũ / bí danh) trong
  `dvr_cowork/vtypes.py` `REGIONS` / `REGION_ALIASES` + `check_dir`; root âm thanh mới thêm `CATEGORY` trong `plan.py`.
- **Thêm kênh YouTube**: `.\dvr.cmd youtube login --key Chann_N` (README mục 3.2).
- **Thêm loài Africa**: `AFRICA_FOLDERS` (scan_source), `KIN` (plan.py, tiếng gọi họ hàng), thư mục AI
  (`tag-source/scripts/make_africa_ai_folders.ps1`).
- **Đổi luật nhịp / âm thanh của beat**: bảng `EMO`, `NAT`, `SIDE_*` trong `story.py` (chạy lại `--selftest`).
- **Đổi model ngữ nghĩa**: đo lại `SEM_LO/SEM_HI` (plan.py) và `MAX_DIST` (memory_gateway.py).

## Từ điển

| Từ | Nghĩa |
|---|---|
| beat | Một đoạn truyện có một cảm xúc (screenplay chia ~30 s; beat sheet có thể chia nhỏ hơn) |
| beat sheet | File Claude viết: câu nào, cảm xúc gì, những shot nào |
| spec | Danh sách shot cho từng câu narration, sinh từ beat sheet |
| slot | Một shot trên timeline (thời điểm + độ dài) |
| THIẾU / WEAK / OK / FALLBACK | Không có clip đúng (đỏ) / tạm được (vàng) / khớp / shot phụ thay thế |
| truth token | `sex=` `age=` `out=kill` `xact=` `no=`: luật cứng của truyện |
| shot phụ (side shot) | Cảnh không có nhân vật chính, chỉ trong khoảng lặng, ≤ 30 % |
| ledger | Clip đã dùng của mỗi kênh, để video sau không lặp |
| handoff | Ghi chú trạng thái hiện tại để phiên sau làm tiếp |
| workspace | Một thư mục kênh `D:\Chann_*` |

## Muse cho thể loại 2 (`fa2`, user 2026-12-17)

| Chỗ | Việc |
|---|---|
| `vtypes.MUSE` / `INTRO_AI` | Số clip Muse tối đa của story 1 (42), độ dài slot (3-8 s = Seedance), phần AI của intro (90 %): đổi số ở đây |
| `plan.py` `muse_story1` | Sau lượt chọn footage đúng: đánh dấu slot THIẾU / WEAK của story 1 có lời narrator; dòng `ai` trước, rồi mỗi câu một shot, sớm nhất trước. Slot THIẾU khác lấp footage ngay |
| `plan.py` `intro_ai` | Intro: Seedance (`seedance.carve_intro`, <= 66 s) rồi Muse cho các shot còn thiếu tới 90 % AI |
| `missing.py` | Mỗi slot một prompt, không gộp (fa1 và fa2 như nhau) |
| `references/missing-prompts.md` | Luật viết prompt "Muse, style 2" |

Giữ dòng nhãn `c1v1_9 | 01:12.0 -> 01:15.5 | 5 s` của mỗi khối prompt (các bước sau đọc dòng này).
