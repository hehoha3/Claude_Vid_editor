# Online sources: Epidemic Sound + Suno (Epidemic back 2026-12-18)

Everything lands in `audio_lib` (config.toml `paths.audio_lib`, default `D:\Audio_lib`), a scan-source audio root like
Amazona `audio`: the doc-edit pools and this skill pick from the LOCAL index. Online only for what the library lacks.
Epidemic files (`[es-...]`, "Epidemic" in the name) are picked only on `videokey.EPIDEMIC_CHANNELS` (Chann_2 / 4).

## Cost order (cheapest first, stop at the first that works)
1. Local library: `plan.py` / `index.py` already search it, plus `Z:\Unseen\SFX` and `Z:\Unseen\Amazona\audio`.
   `fetch.py --have` = counts per folder + ids, no MCP call.
2. Epidemic search + download: free with the subscription, but every search result costs tokens (~1.5 KB per
   recording, ~0.6 KB per SFX). `first` <= 5, filters always, never re-search an id that `--have` lists. The SFX
   search is loose: a title must name the species (2026-12-18: no hippo, giraffe, jaguar, cheetah, baboon, macaw,
   wolf; has elephant, lion, tiger, leopard, chimpanzee, howler monkey, toucan, vulture, savanna / rainforest beds).
   `EditRecording`: exact-length version (<= 300 s) of a chosen track for an intro / a span that must end on a cue.
3. Suno: costs generation credits and download credits (1 per kept take; `account-usage` shows both, the download
   credits are the tight limit, ~37 / month) of the SHARED team account (`taikhoanteamtrung`). Say the credits left in
   the reply.

## Shopping list = what doc-edit could not fill
`plan.py` prints `audio thieu (track kw: slots): {...}`; fetch exactly those cues, music moods by the film's style
(style 2: `BiAn_KhamPha` intro + wonder, `TrungTinh_Quansat` observe, `EmDiu_ThuGian` calm, `HoangDa_ThoDan` tribal).

## Suno Sounds: species voices, natural sounds
`sounds-create {description, title, idempotency_key}` = 2 takes, ~12 s, 1 credit each; ~4 calls at once, then
`rate_limited` (retry 10 s later). Description that works: "Natural field recording[, close microphone]: <animal>
<one concrete call: grunting / snorting / twittering / yipping / booming / sharp alarm snort / breathy hiss>, <place>.
Realistic animal sound only, no music, no voices." Judge EVERY take with `audio-listen` (free, <= 5 open): ask for
JSON `realism` 0-10, `music`, `human`, `artifacts`; keep only realism >= 7 with no music / human. "growl / low / roar
/ sawing / humming" prompts give synthetic drones or a human imitation (lion, hyena, leopard, giraffe all failed):
skip them. Water: the user rejects Suno water (memory feedback_water_sounds_clear): use the library's real recordings.
`audio-download {confirm: true}` = 1 download credit per take; fetch.py `dest: Nature_sound/<species>`, `tags` =
species + the A6 keyword (`call`, `breathing`, ...), never `herd` on a voice (herd = hooves). Then scan + index.

## Suno music (intro, body moods)
`audio-create {instrumental: true, style, title, duration: <s>, lyrics: "[Intro: ...]\n[Build: ...]\n[Drop: ...]",
negative_style}` (structure tags in `lyrics` work with instrumental; no Max Mode unless the user names it) ->
`audio-wait {ids, until: complete}` (~1-2 min) -> `audio-listen` per take (JSON: mood, instruments, vocals, steady
energy, where it changes) -> download only the take used -> fetch.py with `dest: music/<mood>` or `intro`.
Each create = 2 takes. Put "vocals, vocal chops, choir, techno, electronic, synth, EDM, pop, corporate" in
`negative_style` (2026-11-04: labels said techno next to epic). Style 2 body music is gentle, under the narrator:
no big drops, no vocals, a long steady arc (2-4 min).

## Layout (folder = plan.py pool; words in the file name = what plan.py matches)
- `music/<DonDap_KichTinh|RinhRap_NguyHiem|EmDiu_ThuGian|TrungTinh_Quansat|BiAn_KhamPha|HoangDa_ThoDan>/` -> A7
  (plan.py EN_WORDS maps these folder names to mood words)
- `intro/` -> intro.py candidates only (never the body pool)
- `Nature_sound/<species>/` -> A6, A8/A9 fallback, beds. STRICT tracks need EVERY cue keyword and the species (or kin)
  in the name: put them in `tags` ("lion call roar growl").
- `SXF/<riser|hit|whoosh>/` -> A8/A9 (index.py classifies by those words)
- `ambience_sound/<savanna|rainforest|night|river|wind_rustle>/` -> A3-A5 beds (>= 20 s, no water/bird/rain words
  unless the bed is about them)
- `Nature_sound/foley/` -> hooves / paws running, splashes (generic foley)

## Download (one Bash call per batch)
1. Epidemic `DownloadRecording {fileType: MP3, stemType: FULL}` / `DownloadSoundEffect {fileType: MP3}` /
   `DownloadRecordingEdit` -> signed URL (valid ~1 h), several in parallel. Suno `audio-download {confirm: true}` ->
   signed URL (a song made by us costs 1 download credit); never more than once a second (rate_limited).
2. Write `.work/audio_expert/fetch.jsonl`, one line per file:
   `{"source": "epidemic"|"suno", "id", "dest": "music/TrungTinh_Quansat", "title", "author", "bpm", "tags", "url"}`
   (an Epidemic edit: `id` = the edit id, not the recording's, or the dedupe skips it).
3. `.venv/Scripts/python.exe .claude/skills/audio-expert/scripts/fetch.py --batch .work/audio_expert/fetch.jsonl`
   -> file + `<stem>.license.txt` (ledger.py / intro.py read it for audio_licenses.md); ids already there = skip.
4. `scan_source.py audio_lib` (doc-edit sees it) then `scripts/index.py` (audio-expert sees it).

## Rules
- Epidemic license: subscription; the YouTube channel MUST be whitelisted in the Epidemic account or Content ID
  claims the video. Suno: Premier plan, made while subscribed = commercial use allowed (the `.license.txt` says so).
- A track that gets a Content ID claim -> its `[es-xxxxxxxx]` / `[suno-xxxxxxxx]` tag into `.work/library/audio_blocked.txt`.
- `audio_lib` is on D:, Claude never deletes there (CLAUDE.md rule 5): an unwanted track -> audio_blocked.txt or give
  the user the path.
