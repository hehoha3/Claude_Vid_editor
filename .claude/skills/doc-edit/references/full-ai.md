# doc-edit · full-AI >= 25p (a_ folders, any region, every shot generated)

`$E8` = `.venv/Scripts/python.exe -m dvr_cowork ai <cmd> "<video>"`, `$Y` = `.venv/Scripts/python.exe -m dvr_cowork
youtube <cmd>` (one CLI, user 2026-11-05). None of the footage+AI flow applies: plan.py, place.py, intro.py, vo-sync,
light.py / color, Gemini, scan / tag, `_check`, Case 2, the day project. Always **Case 1**: every slot is empty, the
user generates every shot. `python -m dvr_cowork profile context "<video>" --phase voice|ingest|intro|sound|done`
prints the film's pinned numbers (runtime, body, intro cut range), stage and blockers in one line.

**Profile per film** (`video.project.json` + `.production/profile.lock.json`, written by `$E8 init`): the engine reads
the pinned snapshot, never the workspace profile. full_ai v2 (user 2026-12-13): >= 25 min, 2+ stories (scenes
`story: k`), regions frozen (ex-himalaya) / amazon / africa, hook 45–90 s of 2–4 s cuts from reviewed Story 1
body sources, no animal contact / stare-down (`build`). Films pinned to full_ai v1 (hook 90 s ± 20 %, 30–36 cuts from
every story) or full_ai_mountain v1-v3 finish on their pin. Descriptor / snapshot mismatch or a disabled profile -> stop before any write; never
re-pin by hand. **Region prompt locks**: `prompts` stops when `dvr_cowork/fullai/config.toml` has no
`[prompts.regions.<region>]` (amazon / africa until the user writes them): tell the user, never invent the locks.

## Contract (CLAUDE.md rule 1 for this type)

- **Project** = the day project `vid_DDMMYY` of the folder name (`a_<region>_DDMMYY_N` -> `vid_DDMMYY`, shared with that
  day's footage films; films named `vid_DDMMYY_N` keep their name; `resolve_project` in story.json overrides). Per channel bins
  `1. Other_roll`, `2. Attack_roll`, `3. Run_roll`, `4. Audio/{Narrator,Ambience,SFX,Music}`, `5. Graphics`,
  `6. Timeline`; no `7. Open` (footage+AI only). Shots -> `1. Other_roll`, narrator -> `4. Audio/Narrator`, intro song
  -> `4. Audio/Music`, wind / birds -> `4. Audio/Ambience`, SRT -> `5. Graphics/sub-title`. One timeline **`channN_vidK`** in
  `Chann_N/6. Timeline` (created there when missing) + backups `<timeline>_bak_*`. Never write into another
  channel's bin or another video's timeline.
- **Tracks**: V1 picture · A1 the sound of every V1 shot, the **whole** runtime, −12 dB · A2 narrator · A3/A4 wind bed
  per scene after the hook, alternating, 4 s crossfades · A5 birds on calm shots · A7/A8 intro song under the
  hook, fitted to its real end · A9 unused. Starting gains in `dvr_cowork/fullai/config.toml`, not a loudness guarantee. Fade handles 2 s.
- **Runtime** = hook (v2 45–90 s from frame 0 to the black into story 1: `compile_story` fits it to its voice, aim
  ~70, a voice past 90 s fails `build`; v1 pins 90 s ± 20 %) + 30 s setup + body (stories), total inside story.json `duration`'s range (natural policy; films without it: `target_minutes` as nominal); every body shot 3–7 s, mostly 3–5 s (v3 /
  full_ai, user 2026-11-09; v1 / v2 films keep 6–9 s). Hook: cuts of 2–4 s (v2: count from the real hook length,
  70 s ≈ 23; older pins: `preferred_cut_count`) tiling the hook minus the black gap, from body sources, each optionally retimed 1.1–1.25×. Black gap (user 2026-11-06, as
  the 1h films): V1 empty for `[intro] gap_black_s` (0.6 s, `config.toml`) at the window's end, between the last
  intro cut (to black 1.5 s) and story 1 (from black 2.5 s); `done` allows only this V1 gap. Every black fade on V1
  (0:00, intro end, story 1, last shot) is set on that shot's A1 too (user 2026-11-06). Sound bridge: A5
  pre-lap = story 1's bed (`beds.json` first scene) from `[audio] prelap_s` (4 s) before the gap to 4 s into the
  story, 4 s fades, placed by `music` / `finish`; no birds there. A7 hand-edited -> `music` refuses (no
  `--replace`): `.work/scripts/add_prelap.py <video> <song> --apply` adds only the pre-lap.
- **Files**: source `.production/story.json`; `audios/` = `screenplay.md`, `timestamp.md`, `transcript.md`,
  `visual_plan.md`; narrator `voice/1..N.mp3` (legacy `audios/mp3/`); shots `shots/c3v6_1..M.mp4` (older `1..M.mp4`); prompts
  `missing-prompt.txt` (per prompt: label line `shot_id | slot | dur_s s` + one-paragraph prompt; `shot_id` = `c<chann>v<vid>_<n>` = file name, `--only c3v6_3,7` works, `dur_s` = slot + handle); no `lock-assets.md` since 2026-11-24 (every prompt carries the locks). The only
  prompt writer: `$E8 prompts` (never missing.py).
- **Preservation**: numbered file ID = issued prompt ID, never sort order; ID = the file name's trailing number
  (user 2026-11-06: `7.mp4`, `shot_007.mp4`, `shot-7.mp4`, `S07.mp4` = 7; `.mp4` / `.mp3` alike); duplicate IDs
  (`7.mp4` + `shot_007.mp4`), 0, missing / extra numbers, corrupt,
  still-copying or undersized files are refused; user media is never renamed. Resolve writes are additive, backed up,
  and hold the one writer lock `.work/automation/resolve_writer.lock` (busy -> wait, never retry in a loop). Never
  clear, ripple, delete, undo, overwrite or silently re-plan. On failure: report backup + journal, never "done".
- Calling a step = the yes for its documented additive changes and backup (rule 2); one named shot never authorizes
  a rebuild.

## `/doc-edit <video>` — find the folders, then resume

| need | engine reads | look also in (report only) |
|---|---|---|
| narrator `1..N.mp3` (N = voice blocks) | `voice\`, else `audios\mp3\` | `audios\*.mp3`, `*.zip`, other folders of numbered MP3s |
| shots `1..M.mp4` (M = prompt rows) | `shots\` only | `shots_old\`, `shots_v*\`, `clips\`, `*.zip`, other folders of numbered MP4s |

Same two calls as footage / footage+AI (user 2026-11-24): `/doc-edit <video>` = **A** (audio on the timeline +
`missing-prompt.txt`, stop); `/doc-edit after-gen-vid <video>` (or "shots xong" / "đã gen video xong") = **B**.
Incomplete set -> candidates + the copy fix in one AskUserQuestion. Then `$E8 status`:
- `/doc-edit <video>`: no `voice_receipt.json` -> **A. Voice**; `WAITING_FOR_SHOTS` / `WAITING_FOR_REDO` -> say the
  prompts are out and the next call is `/doc-edit after-gen-vid <video>` (no B on this call).
- `after-gen-vid`: `shots\` complete -> **B. Shots**; incomplete -> list the missing numbers, stop.
- `WAITING_FOR_REVIEW` or later -> `$E8 check`, wait for `/doc-edit done <video>`.

### A. Voice -> prompts (one call, then stop)

`$E8 info` (Resolve up, project, fps; else say what to open), then `$E8 voice-ready --apply` = conform -> A2 + SRT
(backup, verified) -> prompts for **every** non-hook slot. Idempotent; never ask for a separate prompts call.
- Conform lists **every** overflowing scene / long pause in one run: no trimming, stretching or guessing. Re-time
  recipe (one question, no re-recording): move whole seconds between shots of the scene and its neighbours (each
  inside the pinned shot range, total unchanged); hook / setup gaps ≤ 6 s get `pause_limit_s` + `pause_reason`.
  Narrator pause limit 4.2 s (user 2026-11-09, `story.PAUSE_S`); the picture keeps changing through it (3–5 s shots).
  Dry-run on a copy (`story.compile_story(copy, durations)`), offer the passing plan, after the yes back up
  `story.json`, rerun.
- v2 film -> v3 (3–7 s shots, 1–2 beats), only while `shots\` is empty: back up `story.json` + `missing-prompt.txt` into
  `.production\`, `dvr_cowork profile migrate <video> --to 3 --apply`, split each shot into two (same moment, second
  half from a new camera) in `story.json`, `$E8 conform` (narration frames must stay), `$E8 voice --apply` (A2
  re-verified), `$E8 prompts --renumber` (old manifest kept, IDs from 1).
- Reply: runtime, A2 count, occupancy, backup, prompt count, `missing-prompt.txt` path, save folder `<video>\shots`
  (`c<N>v<K>_1.mp4…`), next call `/doc-edit after-gen-vid <video>`. **Stop**: "prompts issued", never "shots generated".
- New prompt text on the same slots: edit `story.json` keeping every `duration_s` and voice block -> `$E8 conform`
  -> `$E8 voice --apply` -> `$E8 prompts --reissue` (old manifest kept); list the numbers to regenerate.

### B. Shots -> the whole film on the timeline (one pass, then stop for review)

User 2026-11-06: "shots generated" = steps 1-4 in one go (story V1/A1 -> hook -> every audio track -> finish),
never a stop after step 1; one reply at the end. Then the user calls `/doc-edit done` (render + SEO.md).

1. `after_gen.py finish <video>` (the same script as footage+AI; on a `.production\` folder it runs
   `$E8 shots-ready --apply`) = ingest (exact IDs, full decode, duration, aspect, audio, hashes; unchanged files
   reused; other names in `shots\` -> stop, the user moves them) -> body on V1 / A1 -> contact sheets.
2. **Hook review** (Claude views the sheets; never set `hook_ok` without viewing): every spoiler-free slot with a
   `hook_role` gets `hook_ok` + reviewer, notes, evidence and the clean range `hook_start_s` / `hook_end_s` (peak
   action, no near-contact, no first-frame cut; `hook_speed` 1.1–1.25 only where gait / anatomy stay natural).
   Mark about one Story 1 source per cut (hook s ÷ 3). The hook = Story 1's highlights, never a resolution or a
   generic vista; one cut per source, the opener as before (Story 1's first threat), then Story 1's own order (cause →
   reaction → risk), its unanswered cuts last (the question); retimed cuts have no A1. v2: ≥ 90 % of the cuts from
   Story 1 (`Story 1: X/Y, Other: Z/Y` in hook_selection.md); Story 2+ only past Story 1's last source, same species,
   unnarrated, each flagged `REVIEW` (Claude views it: not the same individual / event, else re-mark). Too few
   Story 1 sources -> `THIẾU Story 1`: widen ranges or mark more before asking for a new Story 1 shot (never filled
   from Story 2+). v1 pins: every story, roles round-robin, threat → … → unanswered.
3. **Sound picks** (only licensed files: `<name>.license.txt` beside it in `D:\Audio_lib`
   (never Pixabay, user 2026-11-27); a missing sound -> audio-expert fetch from Epidemic without asking, then `index.py`):
   - intro song: one tense track ≥ ~60 s with a real ending from `D:\Audio_lib\intro`; `music` cuts it itself (first
     sound at 0:00, drum / bass climax in the middle, the song's own ending into the first story shot, beat-grid
     cuts, 1 s crossfades A7 -> A8 -> A7). `climax_drive` < 0.7 -> a heavier trailer-drums track.
   - `.production/beds.json` `{"S02": "<wind file>", ...}`: one wind per scene after the hook, by feel (calm = soft,
     chase / storm = gusts or blizzard, ridge = thin high wind, ice = creaking); neighbours never share a file.
   - `.production/birds.json` `{"<prompt id>": "<bird file>"}`: calm shots only (traverse, rest, reunion, the end;
     never chase / attack / fall), 2–3 recordings rotated.
4. `$E8 finish "<video>" "<song>" --apply` = hook -> intro cuts on V1 -> song A7/A8 + beds A3/A4 + birds A5 -> check.
   Black fades as footage+AI (0:00 from black 1 s, first story shot 2.5 s, last intro cut to black 1.5 s, last shot
   3 s): report its `black fades` line. Swap a sound: edit the json / pick another song,
   `$E8 music "<video>" "<song>" --replace --apply`. A new hook over a placed intro = `$E8 assemble --apply --rehook`
   (destructive: list the intro items, user yes, backup first).
5. Reply: placed / verified, hook picks, song + bpm + cuts + climax, beds per scene, bird slots, backup, what to
   listen to (`nghe lại 0:08`). **Stop for the user's review**: no colour, no render, no voice / story change.

Redo shots ("làm lại 3, 7, 12"): `$E8 prompts "<video>" --only 3,7,12` (same IDs, same text; plain `prompts` brings
the full list back). The user overwrites `shots\N.mp4` -> `shots-ready --apply` + `finish ... --apply` again
(unchanged items stay); Resolve may show old frames until the clip is relinked (Media Pool -> Replace Clip).

## `/doc-edit done <video>` (user approved; no colour step)

`$E8 check`, then `$E8 done --apply`: validates the **live** timeline (hand edits kept), renders with `YouTube 1080 HEVC`,
never overwrites (`_v2`), returns a job ID. Poll `$E8 render-status` until VERIFIED; RUNNING is never done.

While it renders: **SEO.md** exactly as `references/done.md` B (the same `$Y seo` commands; full-AI differences:
facts from story.json + plan.json, the draft is `.production/seo_draft.json`, titles are written whole, the
description carries the story's AI disclosure; story.json `"lang": "es"` -> digest `LANGUAGE: es`, every text Spanish,
chapter names required). Full-AI title shapes, plain title case, no caps / emoji / colons: **Clash** `<Predator>
Hunts / vs <Mother|Lone|Young> <Prey> [and Her Baby] on a <Deadly Terrain> | <label>` or **Vulnerable moment** `A
<Baby|Young|Lone> <Prey> <situation>… Can It <concrete test>? | <label>`. Label: `Wildlife Documentary`, `Wild
Animals` or the channel's name. Story line ≤ ~80, whole ≤ 100 chars, payoff hidden.

## Recovery (on a failure only)

`voice` / `assemble` are resumable and additive: an item with the same path / range / source-in is kept, a
conflicting one aborts before anything is written; every append is journaled and read back. Partial result -> read
journal + backup, never clear or auto-restore. Source-end mismatch -> fix `[resolve] source_end` in
`dvr_cowork/fullai/config.toml` against `Scripting/README.txt`, the user picks the recovery. Issued prompt IDs are
never redefined; new media hashes reset that clip's approval. SRT append varies by Resolve version: always create +
import under `5. Graphics/sub-title`, report manual placement when it fails. Resolve API gotchas: the resolve-api skill.

## After each step

One line for the video in `.work/knowledge/handoffs/current.md`. Short Vietnamese reply: results, problems, what the
user must check.
