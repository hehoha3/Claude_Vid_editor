# Claude Video Editor: hướng dẫn cho người mới

Hệ thống này giúp bạn làm **phim tài liệu thiên nhiên kiểu BBC Earth** cho các kênh YouTube trong phần mềm dựng phim
**DaVinci Resolve**. Bạn trò chuyện với **Claude** (một trợ lý AI) bằng tiếng Việt. Claude tự làm phần lớn công
việc nặng, và dừng lại ở những chỗ cần bạn quyết định.

Bạn **không cần biết lập trình**. Bạn chỉ cần: cài đặt một lần theo mục 2, rồi mỗi ngày gõ vài câu lệnh ngắn như
trong mục 5.

**Mục lục**
1. [Hệ thống làm gì cho bạn](#1-hệ-thống-làm-gì-cho-bạn)
2. [Cài đặt lần đầu](#2-cài-đặt-lần-đầu-khoảng-1-giờ)
3. [Kết nối Gemini và YouTube](#3-kết-nối-gemini-và-youtube-tuỳ-chọn)
4. [Thư mục và tên gọi](#4-thư-mục-và-tên-gọi)
5. [Làm một video mỗi ngày](#5-làm-một-video-mỗi-ngày)
6. [Những câu bạn hay nói với Claude](#6-những-câu-bạn-hay-nói-với-claude)
7. [Gặp lỗi thì làm gì](#7-gặp-lỗi-thì-làm-gì)
8. [Bảo trì](#8-bảo-trì-dọn-dẹp-cập-nhật)
9. [Từ điển nhỏ](#9-từ-điển-nhỏ)

---

## 1. Hệ thống làm gì cho bạn

| Bạn làm | Claude làm |
|---|---|
| Nói chủ đề / kênh muốn làm | Tìm video đang hot trên YouTube, đưa 3 ý tưởng, viết kịch bản |
| Tạo **giọng đọc** (ElevenLabs) theo kịch bản | Đặt giọng đọc + phụ đề tiếng Việt lên phim |
| Tạo **clip AI** (Veo / Kling) theo câu lệnh Claude đưa | Chọn footage đúng câu chuyện, viết câu lệnh (prompt) cho shot còn thiếu |
| Xem phim và nói chỗ cần sửa | Đặt hình, nhạc, tiếng động, chỉnh màu, sửa theo lời bạn |
| Bấm duyệt | Xuất file phim, viết tiêu đề / mô tả / tags, đăng lên YouTube ở chế độ **riêng tư** |

**Loại video = nguồn hình × thể loại kể** (user 2026-12-16; full-AI đã bỏ 2026-12-15). Tên folder luôn ghi cả hai
(`f1`, `f2`, `fa1`, `fa2`); tên cũ `f_`, `fa_` hoặc không tiền tố = thể loại 1. Thời lượng do bạn chọn, từ 25 phút:

| | Thể loại 1 (mặc định): kể chuyện, có xung đột | Thể loại 2: phim tài liệu |
|---|---|---|
| **`f`**: chỉ footage quay thật | `f1` | `f2` |
| **`fa`**: footage + clip AI (tối đa 20 % thời lượng hình) | `fa1` | `fa2` |

- **Thể loại** quyết định cách viết (`storycraft.md` / `docs-craft.md`), intro, độ dài shot, nhạc, SFX, cách nối cảnh trên V1.
- **Nguồn** quyết định có clip AI không, có câu lệnh (prompt) không, có lấp hết slot ngay không.
- Công cụ tạo clip (`vtypes.GENS`), `fa1` và `fa2` như nhau (2026-12-20): intro >= 90 % là clip AI highlight của
  story 1 (Seedance tối đa 66 s, phần Seedance không đủ thì Muse; clip Seedance hợp với slot THIẾU của story 1 thì
  dùng lại ở đó) + tối đa 42 clip Muse cho slot THIẾU / WEAK 3-8 s có lời narrator ở story 1 (`vtypes.MUSE`);
  `f1`, `f2` không có.

Phim tối thiểu 25 phút, không giới hạn trên; thời lượng thật trong khoảng N × 5/6 đến N × 1.5 (1h → 50–90p, 2h → 100–180p, tuỳ câu chuyện).
Cả hai thể loại (2026-12-20): số story / chương và độ dài từng phần tự do theo nội dung (`.\dvr.cmd profile stories
--minutes 60 --type fa1` chỉ cho ngân sách thời lượng); shot intro 1.5–6 s, shot thân phim 3–12 s; ưu tiên âm thanh
tự nhiên, SFX chỉ khi thật cần. Thể loại 1: kể căng thẳng, lôi cuốn, nhạc tense từ đầu, SFX thiết kế chỉ riser → impact
ở 0:00 và hit ở cú vồ. Thể loại 2: khám phá, học thức, không dùng SFX thiết kế, Cross Dissolve giữa các shot.
Intro: thể loại 1 30–75 s, thể loại 2 80–100 s; câu hỏi rồi CTA ngắn ở cuối.

| Vùng | Là gì |
|---|---|
| `amazon` | Rừng rậm (Amazon, Congo) |
| `africa` | Sa mạc, đồng cỏ savanna châu Phi |
| `frozen` | Núi tuyết, núi cao, băng tuyết, vùng cực (tên cũ `himalaya`; footage thật ở `Z:\AI Document`) |
| `ocean` | Đại dương (đang tắt) |

---

## 2. Cài đặt lần đầu (khoảng 1 giờ)

Làm **một lần** trên mỗi máy. Đi lần lượt từng bước, xong bước này mới sang bước sau.

### Cách mở PowerShell và dán lệnh

Phần lớn việc cài đặt là **gõ lệnh vào PowerShell** (một cửa sổ chữ của Windows):
1. Bấm nút **Start** (logo Windows), gõ `PowerShell`, bấm vào **Windows PowerShell**.
2. Copy một lệnh trong hướng dẫn này (bôi đen, Ctrl+C).
3. Trong cửa sổ PowerShell, **bấm chuột phải** để dán, rồi bấm **Enter**.
4. Chờ tới khi hiện lại dòng có dấu `>` ở cuối, rồi mới dán lệnh tiếp theo.

Chữ đỏ hiện ra nghĩa là có lỗi: chụp màn hình gửi cho người hỗ trợ, hoặc xem mục 7.

### 2.1 Cài phần mềm cần có

| Phần mềm | Cách cài | Ghi chú |
|---|---|---|
| **DaVinci Resolve** 19 trở lên (bản Studio tốt hơn) | Tải ở blackmagicdesign.com | Xem bước 2.2 |
| **Python 3.12** | python.org > Downloads > Windows. Lúc cài **nhớ tick ô "Add python.exe to PATH"** | Quên tick thì gỡ ra cài lại |
| **Git** | Dán vào PowerShell: `winget install Git.Git` | |
| **ffmpeg** (xử lý âm thanh / video) | `winget install Gyan.FFmpeg` | |
| **Node.js** (để chạy Claude) | `winget install OpenJS.NodeJS.LTS` | |
| **Claude Code** | `npm i -g @anthropic-ai/claude-code` | Hoặc cài **VS Code** rồi thêm extension "Claude Code" |
| Ổ mạng chung **`Z:`** | Nhờ người quản lý map giúp | Kho footage, nhạc, tiếng động của nhóm. **Chỉ đọc** |

Cài xong: **đóng hết cửa sổ PowerShell, mở cửa sổ mới**, để máy nhận các phần mềm vừa cài.

### 2.2 Chỉnh DaVinci Resolve (2 việc)

1. **Cho phép điều khiển tự động**: mở Resolve > menu **DaVinci Resolve** > **Preferences** > tab **System** >
   **General** > mục **External scripting using** chọn **Local** > Save. Tắt Resolve rồi mở lại.
2. **Tạo preset xuất phim**: mở một project bất kỳ > trang **Deliver** (biểu tượng tên lửa ở dưới cùng) > chọn
   preset **YouTube** > Format **MP4**, Codec **H.265** > bấm **...** cạnh tên preset > **Save As New Preset**, đặt tên
   đúng **`main_preset`**. Thiếu preset này thì Claude không xuất phim được.

### 2.3 Tải hệ thống về máy

Dán từng dòng:
```powershell
git clone https://github.com/hehoha3/Claude_Vid_editor.git D:\Claude_editor
cd D:\Claude_editor
```
Đúng: có thư mục `D:\Claude_editor` chứa nhiều file.

### 2.4 Cài phần Python (khoảng 10 phút)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\python.exe -m dvr_cowork prefetch
.venv\Scripts\python.exe .work\tools\memory_gateway.py selftest
```
Lệnh thứ 4 tải bộ nhận dạng giọng nói (khoảng 1 GB), nên có thể mất vài phút.

*(Chỉ khi máy có card đồ hoạ NVIDIA, không có thì bỏ qua)* bộ nhận diện con vật (YOLO, khoảng 3 GB):
```powershell
.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cu128
.venv\Scripts\python.exe -m pip install "ultralytics>=8.4"
.venv\Scripts\yolo.exe settings "weights_dir=D:\Claude_editor\.models" "runs_dir=D:\Claude_editor\.work\yolo_runs" sync=False
```

### 2.5 Khai báo thư mục của máy bạn

Mở file `D:\Claude_editor\config.toml` bằng **Notepad** (chuột phải > Open with > Notepad). Tìm và sửa nếu máy bạn
khác:
- `ai_video = 'D:\AI_video'`: nơi bạn lưu clip AI.
- `audio_lib = 'D:\Audio_lib'`: nơi lưu nhạc / tiếng động tải về (Epidemic, Suno).
- `globs = ['D:\Chann_*']`: nơi chứa các thư mục kênh.

Lưu file (Ctrl+S). Để nguyên mặc định cũng được nếu máy bạn dùng đúng các ổ đĩa đó.

### 2.6 Lấy dữ liệu của nhóm

Kho footage đã được "xem" và gắn nhãn sẵn, đóng gói trong một file zip. Xin trưởng nhóm file `team_data_<ngày>.zip`,
chép vào `D:\`, rồi chạy (đổi tên file cho đúng):
```powershell
.venv\Scripts\python.exe .work\tools\team_data.py import D:\team_data_20261024.zip
.venv\Scripts\python.exe .work\tools\memory_gateway.py index
```
Nhóm mới, chưa có gói: bỏ qua bước này. Sau khi cài xong, nói với Claude `/scan-source` rồi `/tag-source` để Claude tự
xem kho footage (lâu, chỉ làm một lần).

### 2.7 Kiểm tra mọi thứ đã chạy

Mở DaVinci Resolve và mở một project bất kỳ, rồi:
```powershell
cd D:\Claude_editor
.\dvr.cmd doctor
.venv\Scripts\python.exe -m unittest discover -s dvr_cowork\tests -t .
```
Đúng: lệnh `doctor` có dòng Resolve ghi **`[OK]`**; lệnh thứ ba kết thúc bằng chữ **`OK`**.

### 2.8 Mở Claude lần đầu

```powershell
cd D:\Claude_editor
claude
```
Lần đầu Claude yêu cầu đăng nhập tài khoản Anthropic: làm theo hướng dẫn trên màn hình. Thấy ô để gõ chữ là xong.
Từ giờ, mỗi lần làm việc chỉ cần hai dòng trên. Dùng VS Code: **File > Open Folder > `D:\Claude_editor`**, rồi mở
khung Claude ở cạnh màn hình.

### 2.9 Kết nối công cụ nhạc, tiếng động, Resolve và thumbnail (khoảng 15 phút)

Claude dùng các công cụ này qua **MCP** (một "cổng kết nối" giữa Claude và phần mềm / dịch vụ khác). Thiếu cái nào thì
chỉ phần việc của nó không chạy, phần còn lại vẫn dựng phim bình thường.

| Công cụ | Claude dùng để | Cần không? |
|---|---|---|
| **Suno** | Tạo nhạc / tiếng động kho còn thiếu vào `D:\Audio_lib` | Nên có, tốn credit tài khoản chung |
| **DaVinci Resolve MCP** | Các thao tác Resolve lặt vặt ngoài script | Nên có |
| **PhotoCraft** | Lệnh `/thumbnail` | Chỉ khi làm thumbnail |

**a) Epidemic Sound:** dùng lại từ 2026-12-18, chỉ cho Chann_2 / Chann_4 (kênh phải được whitelist trong tài khoản
Epidemic). Kết nối connector "Epidemic Sound" trong cài đặt claude.ai; file `[es-...]` trong `D:\Audio_lib` bị bỏ qua ở
các kênh khác.

**b) Suno** (dán vào PowerShell, đang ở `D:\Claude_editor`):
```powershell
claude mcp add --transport http suno https://api.suno.com/mcp
```
Rồi mở Claude, gõ `/mcp` > chọn **suno** > **Authenticate**: trình duyệt mở ra, đăng nhập **tài khoản Suno chung của
nhóm** (hỏi trưởng nhóm). Mỗi lần tạo nhạc và mỗi lần tải một bài tốn credit của cả nhóm (khoảng 6 lượt tải / tháng):
Claude luôn hỏi bạn trước khi dùng.

**c) DaVinci Resolve MCP.** Kiểm tra máy có file này (bản Resolve mới có sẵn):
```powershell
Test-Path "C:\Program Files\Blackmagic Design\DaVinci Resolve\ResolveMCP.exe"
```
Hiện `True` thì dán:
```powershell
claude mcp add --scope user "DaVinci Resolve" -- "C:\Program Files\Blackmagic Design\DaVinci Resolve\ResolveMCP.exe"
```
Hiện `False`: bỏ qua, các script của hệ thống vẫn điều khiển Resolve bình thường (bước 2.2).

**d) PhotoCraft** (chỉ cho `/thumbnail`): cài vào thư mục mặc định. Kiểm tra:
`Test-Path "C:\Program Files\PhotoCraft\photocraft-cli.exe"` phải hiện `True` (cài chỗ khác thì `/thumbnail` báo lỗi).

**e) Cho phép Claude dùng công cụ.** Lần đầu Claude gọi Suno, màn hình hỏi quyền:
- Xem credit Suno (`account-usage`), chờ / xem bài Suno: chọn **Yes, and don't ask again**.
- Tạo bài Suno (`audio-create`) và tải bài Suno (`audio-download`): chọn **Yes** từng lần, đừng cho phép luôn, vì
  tốn credit.

**f) Nhạc tải tay** (Envato, Storyblocks...; không dùng Pixabay nữa): khi `/doc-edit done`, Claude tự ghi danh sách license vào
`audio_licenses.md` của video. Để file nhạc được nhận ra, giữ giấy license cạnh nó:
- Storyblocks: giữ nguyên tên file có `-SBA-<số>`, file `... Storyblocks.pdf` ở cùng thư mục hoặc thư mục cha.
- Suno: Claude tự tạo file `<tên bài>.license.txt` khi tải, không cần làm gì.

**g) Kiểm tra:** `claude mcp list` trong PowerShell (hoặc `/mcp` trong Claude). Đúng: các dòng
**suno**, **DaVinci Resolve** có dấu **✔ Connected**. Dòng khác báo lỗi (ví dụ `filmcraft`) mà bạn không dùng thì kệ nó.

---

## 3. Kết nối Gemini và YouTube (tuỳ chọn)

Không có hai thứ này thì vẫn dựng phim bình thường. Chỉ khác là: thiếu Gemini thì Claude tự dịch / tự viết (tốn hơn
một chút); thiếu YouTube thì không tự tìm trend.

### 3.1 Gemini (miễn phí, khoảng 2 phút)

Gemini là một AI khác của Google. Claude nhờ Gemini viết nháp những đoạn dài, ví dụ SEO, cho đỡ tốn.
1. Vào **https://aistudio.google.com/apikey**, đăng nhập Gmail, bấm **Create API key**, bấm nút copy.
2. Trong PowerShell (đang ở `D:\Claude_editor`):
   ```powershell
   .venv\Scripts\python.exe .claude\skills\gemini-assist\scripts\gemini_bridge.py setup-key
   ```
   Bấm chuột phải để dán key, rồi Enter. **Màn hình không hiện chữ khi dán: bình thường.**
3. Kiểm tra: `.venv\Scripts\python.exe .claude\skills\gemini-assist\scripts\gemini_bridge.py check`. Thấy
   `"ok": true` là xong. Key được cất an toàn trong Windows, không nằm trong file nào.

### 3.2 YouTube (khoảng 15 phút, một lần)

**a) Tạo "chìa khoá" Google** (làm một lần cho cả nhóm kênh):
1. Vào **https://console.cloud.google.com**, đăng nhập Gmail. Ở góc trên, bấm chọn project > **New Project** > đặt
   tên bất kỳ > **Create**.
2. Ô tìm kiếm phía trên: gõ **YouTube Data API v3** > bấm vào kết quả > **Enable**.
3. Menu bên trái **Google Auth Platform** (hoặc "OAuth consent screen") > **Get started**: điền tên app, chọn Gmail
   của bạn, chọn **External** > **Create**. Vào **Audience** > **Test users** > **Add users**: thêm Gmail đang sở hữu
   các kênh YouTube.
4. **Clients** > **Create client** > loại **Desktop app** > **Create** > **Download JSON**.
5. Tạo thư mục `D:\Claude_editor\.secrets\youtube\`, chép file vừa tải vào, đổi tên thành **`client_secret.json`**.

**b) Đăng nhập từng kênh.** Mỗi kênh mang một số: kênh 1 là `Chann_1`, kênh 2 là `Chann_2`...
```powershell
.\dvr.cmd youtube login --key Chann_1
```
- Trình duyệt mở ra: chọn đúng tài khoản / kênh. Gặp "Google hasn't verified this app" thì bấm **Continue**.
- Xong, hệ thống **tự tạo thư mục kênh** theo tên kênh, ví dụ kênh "Wild Peril" thành `D:\Chann_1_WildPeril`. Có sẵn
  thư mục `D:\Chann_1_...` tên khác thì nó tự đổi tên (đóng Resolve / cửa sổ thư mục đang mở nó trước).
- Muốn dừng giữa chừng: bấm **Ctrl+C**. Không đăng nhập trong 5 phút thì tự dừng. Dừng thì không lưu gì.
- Kênh tiếp theo: chạy lại với `Chann_2`, `Chann_3`...

**c) Xem các kênh đã gắn:** `.\dvr.cmd youtube channels`

| Muốn | Gõ |
|---|---|
| Thêm kênh mới (ví dụ kênh 3) | `.\dvr.cmd youtube login --key Chann_3` |
| Gỡ một kênh khỏi máy | `.\dvr.cmd youtube remove Chann_3` |
| Kênh báo lỗi đăng nhập (token hỏng) | `.\dvr.cmd youtube remove Chann_3`, rồi `.\dvr.cmd youtube login --key Chann_3` |
| Gắn số `Chann_3` cho kênh khác | Như dòng trên, lúc đăng nhập chọn kênh mới (thư mục tự đổi tên) |

Gỡ kênh chỉ xoá trên máy này, thư mục kênh vẫn giữ nguyên. Muốn thu hồi quyền hẳn: vào
**https://myaccount.google.com/permissions** > gỡ app. Một số `Chann_N` đang dùng thì phải gỡ trước rồi mới gắn lại
được.

> Video đăng lên luôn ở chế độ **riêng tư (private)**. Bạn tự chọn công khai / hẹn giờ và thumbnail trong YouTube
> Studio. Mỗi ngày Google cho miễn phí khoảng 6 lần đăng video.

---

## 4. Thư mục và tên gọi

```
D:\Chann_1_ShadowCanopy\          <- thư mục một kênh (tự tạo khi đăng nhập YouTube)
    fa1_es_amazon_051126_1\        <- một video: <loại><thể loại>_<giọng>_<vùng>_<ngàyThángNăm>_<số thứ tự>
        audios\                   <- kịch bản (Claude viết) + giọng đọc của bạn
        shots\                    <- (fa1 / fa2) clip AI bạn tạo cho video này, tên = shot_id (c1v1_7.mp4)
        thumb\                    <- thumbnail (/thumbnail); done.jpg = bản bạn chọn để đăng
        Done_<video>.mp4          <- file phim xuất ra (/doc-edit done)
    _done\                        <- bạn tự kéo video đã xong vào đây
    _pushed\                      <- thư mục riêng của bạn: Claude không bao giờ đụng vào
```
- **Tên video**: `fa2_en_africa_121126_2` = footage+AI, thể loại 2 (tài liệu), giọng tiếng Anh, vùng africa, ngày 12/11/2026, video thứ 2 trong ngày của kênh.
  Claude tự đặt tên. Video cũ không có tiền tố (`africa_101126_1`, `himalaya_101126_3`) vẫn chạy như trước.
- **Giọng đọc**: mỗi dòng của kịch bản là một file, đánh số 1, 2, 3... đúng thứ tự (`1.mp3` = dòng 1).
- **Clip AI**: lưu đúng tên ở mã `shot_id` đầu mỗi khối prompt của `missing-prompt.txt`: `c<kênh>v<video>_<số>`, ví dụ câu lệnh số 7 của
  Chann_1, video 1 là `shots\c1v1_7.mp4` (video cũ: `7.mp4`). Clip muốn dùng lại cho nhiều video thì lưu vào kho
  `_check` của vùng (`/doc-edit ingest` xếp nó vào kho).

**Trong DaVinci Resolve**, mỗi video có:
- **Một timeline `channN_vidK` cho mỗi video** (Channel N, video thứ K trong ngày; project ngày `vid_DDMMYY`): đây là bản dựng. Các bản sao lưu tên `channN_vidK_bak_...` (Claude tạo trước khi sửa lớn) giúp
  quay lại khi cần.
- **Các bin** (thư mục trong Media Pool): `1. Other_roll`, `2. Attack_roll`, `3. Run_roll` (hình theo hành động),
  `4. AI_roll/vidK` (mọi clip AI / generated của video K), `5. Audio` (giọng đọc, nhạc, tiếng động),
  `6. Graphics` (phụ đề), `7. Timeline`.
- **Các track âm thanh**: A1 tiếng gốc của clip (footage / footage+AI để trống),
  A2 giọng đọc, A3–A4 nền không khí, A5 nền thứ ba (chim / chuyển nhạc), A6 tiếng tự nhiên, A7 nhạc, A8 tiếng động
  tự nhiên, A9 tiếng động thiết kế (riser → impact ở 0:00).
- **A6 dày ở cả hai loại** (từ 2026-12-15): hầu hết shot có con vật đều có tiếng tự nhiên, cách nhau ≥ 4 s (cùng một
  tiếng lặp lại sau ≥ 8 s), chỉ thứ micro ở đó nghe được: tiếng kêu ở mọi cỡ cảnh; foley (bước chân, ăn, uống, thở,
  sột soạt) chỉ close_up / medium; cảnh wide chỉ khi chạy (đàn / bước chân); aerial không có. Phim `frozen` giữ luật
  cũ (A6 = gió, chim ở đầu / cuối story). A9 (riser / hit / whoosh) vẫn chỉ ở chỗ đổi trạng thái.

---

## 5. Làm một video mỗi ngày

Mở **DaVinci Resolve** (Claude cần Resolve đang mở), rồi mở **Claude** (mục 2.8). Sau đó chỉ cần gõ câu lệnh vào ô
chat của Claude. Mỗi lệnh bắt đầu bằng dấu `/`. Claude trả lời bằng tiếng Việt và luôn nói rõ bước tiếp theo bạn cần
làm.

### Bước 0: Kịch bản (cả hai loại)

Gõ: **`/create-doc-mov Chann_1`**. Muốn dựa theo một video mẫu: **`/create-doc-mov Chann_1 <link YouTube>`**.

Claude hỏi loại video + vùng + thời lượng (nếu bạn chưa nói), tìm video đang hot, đưa 3 ý tưởng để bạn chọn, tạo
folder video (`f1` / `f2` / `fa1` / `fa2`...) rồi viết kịch bản vào `audios\`. Bạn đọc kịch bản rồi **tạo giọng đọc**: mỗi
dòng của file `transcript` là một file mp3, đặt tên theo số.

### 5.1 Video footage (`f1`, `f2`) và footage+AI (`fa1`, `fa2`)

| Lần | Bạn gõ | Claude làm | Bạn làm tiếp |
|---|---|---|---|
| 1 | `/doc-edit D:\Chann_1_ShadowCanopy\fa1_es_amazon_051126_1` | Đặt giọng đọc + phụ đề, chọn footage cho từng câu, dựng intro + thân phim; `fa1` / `fa2`: câu lệnh Seedance cho intro + tối đa 42 câu lệnh Muse cho story 1 (+ shot intro Seedance không đủ). Rồi dừng | `fa1` / `fa2`: tạo clip AI theo câu lệnh, lưu vào `shots\` đúng tên `shot_id`. Clip có logo: `/doc-edit logo` rồi `/doc-edit delogo` |
| 2 | `fa1` / `fa2`: `/doc-edit after-gen-vid <video>`; không tạo clip: `/doc-edit fill-THIEU <video>` (`f1` / `f2` bỏ qua bước này: lần 1 đã lấp đủ, chỉ báo slot chưa tốt) | Đặt mỗi clip vào đúng chỗ của nó, lấp nốt chỗ THIẾU bằng footage có sẵn, chỉnh màu, kiểm tra khung hình. Rồi dừng | Xem phim trong Resolve, nói chỗ cần sửa |
| 3 | `/doc-edit done <video>` | Ghi license nhạc, xuất `Done_<video>.mp4`, viết `SEO.md` (3 tiêu đề, mô tả, tags) = xong video | Kiểm tra file phim |

`fa1`: clip AI chỉ nằm trong story 1 (intro: footage + clip Seedance của story 1; câu lệnh tạo clip chỉ cho đoạn này, sau đó toàn footage có sẵn);
`fa1` / `fa2`: clip Seedance trong intro, tối đa 42 clip Muse trong story 1. Tối đa 20 % thời lượng hình; phim `f1` / `f2` không dùng clip AI. Màu tự chỉnh lại khi cần: `/doc-edit color`.

**Độ dài shot** (`dvr_cowork/vtypes.py` `SHOT` / `INTRO_SHOT`, mọi phim, 2026-12-20): thân phim 3–12 s (plan.py báo lỗi
< 2 s hoặc > 15 s, cảnh báo ngoài 3–12 s); intro 1.5–6 s (lỗi < 1 s / > 8 s).

**Mở đầu 0:00 (thể loại 1):** màn hình đen + tiếng dây đàn rít lên → cú impact (~0:01), shot mở đầu và
nhạc intro vào đúng cú hit, narrator từ 0:03.6, rồi intro 30–75 s. Thể loại 2: hình vào từ đen ngay 0:00, không impact, intro 80–100 s (mở đầu theo một cảm xúc: yên tĩnh, kỳ thú, khó khăn, bí ẩn hoặc thay đổi; docs-craft.md).
Claude tự chọn cú impact (`D:\Audio_lib\SXF\impact`, hai phim cùng ngày không trùng).

**Mẹo:** lấy đường dẫn video bằng cách mở thư mục video trong Windows, bấm vào thanh địa chỉ ở trên, Ctrl+C, rồi dán
vào sau `/doc-edit `.

### Xem video đang ở bước nào

Gõ **`/doc-edit status`**. Claude liệt kê mọi video, mỗi video đang ở bước nào và lệnh cần gõ tiếp.

---

## 6. Những câu bạn hay nói với Claude

Nói tự nhiên bằng tiếng Việt, kèm thời điểm (phút:giây) trên timeline:

| Bạn nói | Claude làm |
|---|---|
| "ở 12:30 đang là clip gì?" | Cho biết tên clip, nguồn |
| "đổi shot ở 00:43, đang có cá sấu" | Thay đúng một shot đó |
| "shot ở 21:38 có logo góc trên trái" | Xoá logo |
| "đoạn 12:00–14:00 cần căng hơn" | Gợi ý / sửa nhịp, nhạc |
| "dùng title 2" | Đổi tiêu đề YouTube |
| "nhớ là ..." | Ghi nhớ quy tắc cho các lần sau |
| `/thumbnail` + kéo ảnh vào | Làm thumbnail 4K có chữ + logo kênh |
| `/review-frame 01:10` | Nhận xét màu / khung hình tại thời điểm đó |
| `/research-youtube africa-wildlife` | 20 video nhiều view nhất 10 ngày qua |
| `/research-youtube rising africa-wildlife` · `competitors --watchlist africa` · `outliers --watchlist africa` | Ứng viên đang lên / video mới của kênh đối thủ / video vượt mức kênh (watchlist trong `config/research_youtube.toml`; VPH & outlier ratio chỉ khi Google chấp thuận derived metrics) |

**Màu trên timeline / trong plan (footage+AI):** **OK** = khớp câu chuyện; **WEAK** (vàng) = tạm được, nên xem lại;
**THIẾU** (đỏ) = cần clip AI; **FALLBACK** = shot thay thế gần đúng.

**Claude sẽ hỏi lại** trước khi làm việc có thể mất dữ liệu (xoá clip, đặt lại cả timeline, áp màu...). Bạn trả lời
"yes" thì nó mới làm. Gọi đúng lệnh của một bước (ví dụ `/doc-edit color`) là bạn đã đồng ý cho bước đó.

---

## 7. Gặp lỗi thì làm gì

Thông thường **Claude tự nói lỗi và cách sửa** bằng tiếng Việt. Một số lỗi hay gặp:

| Thấy | Làm |
|---|---|
| "DaVinci Resolve is not reachable" / Claude nói không thấy Resolve | Mở Resolve và mở đúng project; kiểm tra lại bước 2.2 mục 1 |
| `py` hoặc `python` không chạy | Cài lại Python, **tick "Add python.exe to PATH"**, mở PowerShell mới |
| Clip trong Resolve báo **Media Offline** (khung đỏ) | Nói với Claude "relink lại media" |
| Không thấy ổ `Z:` | Map lại ổ mạng (nhờ người quản lý) |
| `No Gemini API key saved` | Làm lại mục 3.1 |
| Lỗi đăng nhập YouTube (`not logged in`, `token invalid`, `revoked`) | Bảng ở mục 3.2 c, dòng "token hỏng" |
| `Another writer owns ...` | Claude đang làm một việc khác trong Resolve: chờ xong |
| `quotaExceeded` | Hết lượt YouTube miễn phí trong ngày: chờ khoảng 14–15 giờ chiều (giờ VN) |
| Resolve chạy chậm dần | Nói với Claude "dọn bớt backup timeline" |
| Muốn kiểm tra tổng thể | Chạy lại bước 2.7 |

Vẫn không được: chụp màn hình lỗi, gửi cho Claude (kéo ảnh vào ô chat) hoặc người hỗ trợ.

---

## 8. Bảo trì: dọn dẹp, cập nhật

**Dọn file thừa** (an toàn: lệnh đầu chỉ liệt kê, không xoá gì):
```powershell
cd D:\Claude_editor
.venv\Scripts\python.exe .work\tools\cleanup_workspace.py
.venv\Scripts\python.exe .work\tools\cleanup_workspace.py --apply
```
Xem danh sách ở lệnh đầu trước, thấy ổn mới chạy lệnh thứ hai (xoá thật). Công cụ này không bao giờ đụng vào footage,
kho dữ liệu của nhóm hay video đang làm.

**Cập nhật bản mới** (khi trưởng nhóm báo có bản mới):
```powershell
cd D:\Claude_editor
git pull
.venv\Scripts\python.exe -m pip install -e .
```

**Luật an toàn Claude luôn tuân theo**
- Ổ `Z:` chỉ đọc, không bao giờ ghi / xoá. Thư mục `_pushed` là của riêng bạn.
- Claude không tự xoá file: nó đưa lệnh để bạn tự chạy.
- Luôn sao lưu timeline trước khi sửa lớn.

---

## 9. Từ điển nhỏ

| Từ | Nghĩa |
|---|---|
| **Claude** | Trợ lý AI bạn trò chuyện để dựng phim |
| **Lệnh `/...`** | Câu bắt đầu bằng `/` gõ cho Claude, ví dụ `/doc-edit` |
| **PowerShell** | Cửa sổ gõ lệnh của Windows (chỉ dùng khi cài đặt / bảo trì) |
| **Project (Resolve)** | Một "hồ sơ" dựng phim trong Resolve; nhiều kênh làm cùng ngày có thể dùng chung một project |
| **Timeline `channN_vidK`** | Bản dựng của video K, Channel N trong project ngày `vid_DDMMYY` |
| **Bin** | Thư mục chứa clip / âm thanh trong Resolve |
| **Track** | Một "làn" trên timeline: V1 hình, A1–A9 âm thanh |
| **Footage** | Đoạn phim quay thật trong kho của nhóm |
| **Clip AI** | Đoạn phim tạo bằng AI (Veo, Kling...) |
| **Prompt / câu lệnh** | Đoạn mô tả Claude viết để bạn dán vào công cụ tạo clip AI |
| **THIẾU** | Chỗ trên phim chưa có hình phù hợp |
| **Render / xuất phim** | Tạo file video hoàn chỉnh `Done_<video>.mp4` |
| **SEO** | Tiêu đề, mô tả, tags giúp video dễ được tìm thấy trên YouTube |
| **Chann_N** | Số thứ tự của kênh YouTube trên máy này |
| **Vùng** | amazon / africa / frozen / ocean |

Muốn hiểu bên trong hệ thống hoạt động thế nào: [docs/SYSTEM.md](docs/SYSTEM.md).
