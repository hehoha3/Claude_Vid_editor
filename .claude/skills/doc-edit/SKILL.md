---
name: doc-edit
description: Documentary edit in Resolve, source x style (f1 / f2 / fa1 / fa2), any region (amazon / africa / frozen), >= 25 min - new video(s), plan, missing-prompts (fa1 / fa2: intro Seedance + story 1 Muse max 42), logo, delogo, ingest, fill, fill-THIEU, after-gen-vid, color, place, reframe, done (render + SEO.md), seo, status. Use for /doc-edit, a pasted `D:\Chann_*\<video>` path, "lên plan / prompt cho shot thiếu", "lấp slot thiếu", "đồng bộ màu", "check folder _check", "đã gen video xong", "xong video", "viết SEO / title / tags".
model: sonnet
---

# Doc edit

## Pasted path -> the video's folders
1. Video folder = the pasted path or its nearest parent `D:\Chann_*\<video>` (holds `audios\` or `shots\`). `_pushed` / `_done` in the path -> stop (CLAUDE.md rule 5).
2. One call maps the media (`_pushed` never entered):
   `find "<video>" -maxdepth 3 \( -name _pushed -prune \) -o -type f \( -iname "*.mp3" -o -iname "*.wav" -o -iname "*.mp4" -o -iname "*.mov" -o -iname "*.zip" \) -printf "%h\n" | sort | uniq -c`
   (zips: list by name, never extract).
3. `<video>\audios` = the `<audios-folder>` of new-video.md.
Media not where the step reads them (MP3s outside `audios\`, shots outside `shots\`, only a zip, two
candidate sets) -> one AskUserQuestion: each candidate (path, count, missing / extra numbers, newest date) + the fix
(copy into the read folder with `shutil.copy2`, source kept, or the user moves it). Never pick a set by its name.

## Video type first
`.venv/Scripts/python.exe -m dvr_cowork profile detect "<video>"` -> `type` (source) + `style` + `engine` + `region`
(folder prefix `f1 f2 fa1 fa2`; no digit `f_` / `fa_` / older = style 1; else the files of an older film; `unknown`
-> ask; full-AI `a_` was removed 2026-12-15). The style decides how it is cut (intro, shot length, music, SFX, V1
joins); the source decides AI clips, prompts and whether every slot is filled at once (user 2026-12-16):

| | style 1 (default): story, conflict | style 2: documentary |
|---|---|---|
| `f` real footage only | `f1`: plan + place in one run | `f2`: plan + place in one run |
| `fa` footage + AI | `fa1` | `fa2` |

Both `fa` styles alike (user 2026-12-20): the intro >= 90 % AI clips of Story 1's highlights (Seedance <= 66 s, the shots it cannot cover Muse; a Seedance clip that fits a story 1 THIẾU slot is used there too) + Muse on <= 42 story 1 slots (THIẾU / WEAK, 3-8 s, under the narrator), the rest real footage. Every film: intro shots 1.5-6 s, body 3-12 s (`vtypes.INTRO_SHOT` / `SHOT`).

- **fa1 / fa2** (old `fa_` = fa1, footage_ai_long) -> everything below; AI <= 20 % of the footage time, only in the intro and story 1 (plan.py open_ok, every region): plan, intro music, re-plan, prompts (intro Seedance + story 1 Muse), place, stop for the clips, `/doc-edit after-gen-vid` (user says no Seedance -> `--no-seedance`).
- **f1 / f2** -> no AI, no generated video, no missing-prompts / Seedance / Case 1 / ingest /
  after-gen-vid / fill-THIEU / logo: `/doc-edit <folder>` = plan + place in one run (new-video.md "f1 / f2 films"):
  plan.py fills every slot (fill-THIEU tiers: right or similar species, good place / landscape; no V1 gap);
  reply = the weak slots (`jobs fill-report`). V1 joins, intro and shot lengths by the style (`vtypes.SHOT` / `INTRO`).
- **ocean_long**: disabled, the router refuses it.
- Neither / bare `/doc-edit status`: `state.py status`.

## Working rules
- The user calls each step; no "tiếp" chain, no "next step" line. The one chain: `/doc-edit after-gen-vid` (below).
  A line that strings several skills / steps together (retired 2026-12-24) runs none of them, not even the first:
  ask which single step (`/doc-edit ingest`, `ingest --fill`, `color`, `done` ...).
- Run the step's script, read only its summary stdout (`| tail` / `grep`); never explore code to run a step. Media is
  rendered only by `done`.
- Resolve steps need the day project `vid_DDMMYY` open (`dvr_cowork info` once per session; else stop, ask). One failing
  clip never stops a step (name it).
- Calling a step's command = the yes for the change its row names (CLAUDE.md rule 2); other destructive flags
  (`--replace`, `--force-clear`) still need an explicit yes.
- Parallel: narration A in the background while B plans; tag batches = up to 4 background agents. Never poll.
- One Resolve writer at a time (`backup_timeline` lock): `another Resolve write is running` -> wait for its notification.
- **Frame check** (after `color` / `after-gen-vid`, user 2026-11-14): `DVR_TIMELINE=channN_vidK dvr_cowork frames --at
  <>= 12 positions: >= 2 per story, AI clips, story joins> --stats --gemini`. Claude Reads the 1280 px `view\` copies (max 6 per pass, a second
  pass when more; never drop one): every `FLAG` / `?` still, every still whose stats stand out (cast, luma, sat vs the
  others), and 2 `OK` stills of different stories as control. A control that is wrong = Gemini missed it -> Read every
  remaining still, say so. Gemini error / no verdicts -> Read 6 stills (old way). Reply: frames checked (Gemini N,
  Claude K), flags confirmed / rejected, fixes.

Tracks / bins / timeline: CLAUDE.md rule 1 (`place.a1_ok`; A3/A4 bed alternating, 4 s crossfades, ~-32 LUFS; A5
story-1 pre-lap + music crossfade tails). `4. AI_roll/vidK`: plan.py prefers only the clips the user put in that sub-bin,
not `open_placed.txt`.

## Day project
Project `vid_DDMMYY`: top bins `Chann_N` with sub-bins 1-7. The channel comes from the path
(`D:\Chann_2_*\...` -> `Chann_2`): vo-sync, place.py, intro.py, ledger, after_gen.py set it themselves; any other Resolve
command runs with `DVR_TIMELINE=channN_vidK` in front. Same folder name in two channels: work key `<video>__Chann_N`
(`dvr_cowork/videokey.py`); a bare name needs `DVR_CHANNEL=Chann_N`. File work of several videos in parallel agents;
Resolve writes one at a time. Intro rule (user 2026-11-09): no intro shot (opener included) of a footage-type video may be in
the intro of another video of its channel within 7 days (plan.py `intro week` line + guard; `ledger.intro_week`),
planned-only videos and "4. AI_roll" clips included; never lift it by hand.

## After the prompts: Case 1 / Case 2 per video
`/doc-edit <audios...>` ends when the video is placed and `missing-prompt.txt` (Muse: story 1 + the intro shots Seedance misses) + `seedance-prompt.txt` (Seedance, the intro) are out: reply THIẾU
count + timecode ranges + prompt numbers, then wait (never a fallback; Claude never opens Muse / Chrome and never
generates footage; Seedance clips: `<video>\shots\cNvK_seedanceH.mp4`, placed by after-gen-vid like the others). State: `python -m dvr_cowork.jobs status`. The user decides per video; record it with
`jobs decide <video> ingest|fill-existing "<their words>"`:
- **Case 1** ("đã generate / lưu clip vào `shots`") = `/doc-edit after-gen-vid <video>`. Clip -> slot = its name
  (`shot_id` of `missing-prompt.txt` / `seedance-prompt.txt`); `still copying` -> wait; `broken` -> list for the user; a clip not named after
  this video's prompts -> ask whose. One home (user 2026-11-13): every generated clip of a video is in its own
  `<video>\shots`: plan.py puts each on its own slot only (any slot, no tags), never filed, never another slot
  (`shots/: N one-time clips`). after-gen-vid never reads the region `_check`: that is the shared library folder
  (filed by `/doc-edit ingest`, reused across videos under the ledger rules).
- **Case 2** ("không generate nữa, fill THIẾU bằng footage có sẵn") = `/doc-edit fill-THIEU <video>`, no second ask.
  Fill-THIEU = 100 % of the slots: strict pass, then soft gates dropped (sex / age / kill / resting / xact; FALLBACK
  cyan); then a last-resort pass (user 2026-11-29: no black slot after fill-THIEU / after-gen-vid): least-used clip of
  the nearest tier, reuse caps + light dropped, `no=` / biome / AI cap / intro week kept (tier D); a slot still empty
  then takes a shot the film already shows, landscape first, else any clip long enough (user 2026-12-10: no THIẾU
  after after-gen-vid / fill-THIEU; only biome, AI cap and intro week hold; tier D `reuse`). Before them hard gates
  never loosen (`no=`, biome, day / night, species tier order). Reply from `jobs fill-report <video>`
  (tiers A exact / B strong / C context / D last resort, `any light` flags, THIẾU + refusals).
- Generated clips (`jobs check` accepted them for this video): with `--sub-broad` every one goes on its own slot
  (start nearest its prompt's `tc_in`, whole clip, also a `pin=none` slot; filed or still in `_check`, issues ignored:
  `_check` ones WEAK + note; logo / text ones stay out -> delogo). plan prints `generated: N/M usable, K on V1, unused ...`.
- "clip X sai loài" -> `jobs reject <video> "<path fragment>" "<why>"`, then the user's step as usual.
- Mixed videos: each its own case and channel; a clip never goes to another video's bin / timeline.
- Fill is never a yes to render. Cost check: `jobs metrics --days=7`.

## Region
The folder name says it (`fa2_en_africa_*`; old `africa_*`, `himalaya_*` = frozen, `congo_*` = amazon); else ask. Spec first line
`# REGION <region>`; plan / fill / prompts use only that region's footage.
| region | footage roots |
|---|---|
| amazon | `Z:\Unseen\Amazona\video` + `D:\AI_video` (root `ai`) |
| frozen | `Z:\AI Document` (root `frozen_video`, real footage despite the name; species folders) + `D:\AI_video\_frozen` (root `frozen_ai_check`: new clips in `_check`, filed by `organize.py --frozen`) |
| africa | `Z:\Unseen\Động vật\AAA Trên cạn` (its `AI_copyright\` = AI; `bản quyền\` NEVER used) + `Z:\Unseen\savannah` + `D:\AI_video\_africa` (root `africa_ai_check`: new clips in `_check`, filed by `organize.py --africa`) |
- Audio roots shared: `Z:\Unseen\Amazona\audio`, `Z:\Unseen\SFX`, `D:\Audio_lib`. Plan prints `audio thieu` ->
  audio-expert fetch, plan again.
- Africa footage is tagged per species when a film needs it (new-video.md B1b).

**Story first** (style 2: chapter topic -> evidence shots): shots show what the story must make the viewer understand (bible + `# HOOK` blueprint -> shot lines
with truth tokens `sex=` `age=` `out=kill` `xact=` `no=` that plan.py enforces; no true clip = THIẾU). `story.py brief`
-> beat sheet -> `story.py expand` -> spec.txt (new-video.md B1-B2). Before a spec read
`references/biome-story-pacing.md` (`# BIOME savanna` / `rainforest`). Opening (edit-grammar "Opening"): style 1 black +
riser -> impact at ~0:01, the epic opener on the hit, then Story 1 only to the intro end (30-75 s); style 2 black 0:00 -> 1 s
(no riser / impact), the opener fades in, docs intro 80-100 s on the narrator (docs-craft.md "Intro"), any chapter, then
the style 1 ending: landscape to black, black gap, chapter 1 from black (user 2026-12-17).

## Commands
| command (user's words) | runs | reply |
|---|---|---|
| `/doc-edit <audios-folder> [...]` | `references/new-video.md` per video: preflight -> A narration (background) + B plan -> C intro music + re-plan -> D prompts (fa1 / fa2: intro Seedance + story 1 Muse <= 42; f1 / f2 none) -> E place on empty tracks (f1 / f2: + reframe, gaps, fill-report); several folders = one agent per video for B, then a new one per video for D (never resume B: expired cache), A / C / E one after the other | new-video reply |
| `/doc-edit after-gen-vid <video> [--no-seedance]` ("đã gen video xong"; "không có Seedance" = the flag) | ONE `after_gen.py finish <video> [--no-seedance]` (run_in_background): jobs check of `<video>\shots` only (user 2026-11-13; no tagging; copying / broken -> STOP) -> plan `--sub-broad` (= fill-THIEU incl. last resort: THIẾU 0, no black slot) -> place `--fill` -> `gen_swap.py --apply` (V1 items at a generated clip's slot replaced, Orange, backup) -> `place.py --a1-only` (footage+AI: AI audio on free A1) -> gaps -> fill-report -> `reframe.py --fill-only --apply` (top/bottom bars -> light zoom, backup) -> light.py plan + apply (backup) -> the 4 black fades last (user 2026-11-24: on the timeline for review, not only at render) -> frame check (Working rules); the command = the yes for all of it. | one reply: shots clips checked (stray / broken), generated used / unused, placed, swapped, THIẾU left, color spread, frames checked, backups |
| `/doc-edit plan` | B2-B3 of new-video.md (`story.py expand` when beats exist) with the WEAK pin round | B reply part 3 |
| `/doc-edit missing-prompts [mm:ss-mm:ss]` | `references/missing-prompts.md` (intro Seedance + its Muse, story 1 Muse; `--range=A-B` narrows the Muse slots); stop there | prompts reply + Seedance shots, s |
| `/doc-edit logo` | `hide_logo.py "D:\AI_video\_check"` (africa: `_africa\_check`) | LOGO / SUSPECT + `.work\hide_logo\check_list.txt` |
| `/doc-edit delogo` | `hide_logo.py --list` (background) -> `_nologo` copies (africa: env `NOLOGO_DIR`) | done, REVIEW FIRST, FAILED |
| `/doc-edit ingest` | scan root (`ai` / `africa_ai_check`) -> tag-source prepare / agents / apply -> `organize.py [--africa] --apply` -> scan | tagged, filed, kept in `_check` (why) |
| `/doc-edit fill [--sub mm:ss]` | `plan.py <audios> [--late-sub --late-sub-t=<s>]` or `--sub-all` -> `place.py <video> --fill` (`references/place-fill.md`) | THIẾU left, placed, backup |
| `/doc-edit fill-THIEU [<video>]` (only on this command / phrase) | `plan.py <audios> --sub-broad` -> `place.py <video> --fill` -> `gen_swap.py <video> --apply` when plan printed generated clips not on V1 | filled (timecode -> clip, tier), off-light ones, THIẾU left |
| `/doc-edit fallback-species [<video>] [mm:ss-mm:ss]` | `fallback_swap.py <video> --range=A-B` dry run, then `--apply` (backup; hand-changed + intro fade shots untouched; Teal) | swapped, left alone, KEEP |
| `/doc-edit ingest --fill [--sub mm:ss]` | `ingest` then `fill`, then stop for review | tagged, filed, THIẾU left, placed |
| `/doc-edit place` | `references/place-fill.md` | backup, placed, deviation, gaps, audio, markers |
| `/doc-edit color` ("đồng bộ màu") | load `/colorist`: `light.py plan` -> golden-grass preview -> `apply` (backup) -> frame check (Working rules) | spread before -> after, AI toned down, frames checked |
| `/doc-edit done [<video> ...]` ("xong video") | `references/done.md`: A `ledger.py done <video>` (run_in_background): ledger, `audio_licenses.md` when missing (`--licenses` rewrites; alone: `ledger.py licenses <video>`), render `Done_<video>.mp4` (a checked one is kept); B while it renders: `youtube seo` digest -> `seo_draft.json` -> `youtube seo --write` = `<video>\SEO.md` (3 titles, description, tags) | licenses (count), `master:` line, `render:` line (file checked: length = timeline, video + audio), SEO.md: 3 titles + vidIQ scores, tags count, FLAG |
| `/doc-edit seo [<video>]` | B of `references/done.md` alone (no render) | SEO.md path, 3 titles, FLAG |
| `/doc-edit status` | `state.py status` (files only) | the table |
| `/doc-edit reframe [<video>]` | `references/reframe.md` | |

Paths: `plan.py` takes `<video>\audios`; `place.py`, `gen_swap.py`, `fallback_swap.py`, `after_gen.py` take `<video>`.

## After a step
- Every place / fill / swap / color apply leaves a backup timeline: `dvr_cowork backups` (one line); a kind > 3 ->
  offer `dvr_cowork backups --keep 3 --apply` (user yes).
- Benchmark after a rule change: `scripts/bench_story_first.py <video>`; `plan.py <folder> --spec=<file> --out=<dir>`.
- `state.py diff <video>` only when the user asks or a step must not undo hand edits it cannot see.
- Update `handoffs/current.md` (the video's line in place).
