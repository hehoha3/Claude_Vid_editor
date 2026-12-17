---
name: create-doc-mov
description: "The only narration writer, >= 25 min films of a source (f footage, fa footage+AI) x a style (1 story, 2 docs): f1 / f2 / fa1 / fa2, any region (amazon / africa / frozen): the four files (Screenplay, transcript.md, Timestamp_EN_VI or _ES_VI, Visual_Edit_Plan) in <video>\\audios, narrator English (en) or Spanish (es) (write, upgrade, re-time to 1..N.mp3). Use for /create-doc-mov, \"viết kịch bản phim mới\", \"tạo Screenplay / transcript / Timestamp\", or \"căn lại timestamp theo mp3\"."
---

# create-doc-mov

## Start of a new film: type -> trends -> 3 options -> changes? -> write (user 2026-11-04)

An existing source (`four_files.src.md`) is jobs A/B: skip this.
0. **Channel list** (`/create-doc-mov chann1 chann2 chann3 …`, user 2026-11-05): one new film per named channel, no
   limit on channels or films (a channel named twice = two films; each extra film = its own `new_video.py` call). Step 1 for all films first (one question per film, AskUserQuestion holds 4: more films = more
   calls), then steps 2–4 + write film by film in the order given, each film fully separate. No stop between films
   (user 2026-11-24): a film's four files PASS -> post its summary (step 7) and start the next film at once.
1. **Type + region + minutes + narrator language** (user 2026-11-12; language 2026-11-17; style 2026-12-16): type =
   source + style, `f1 | f2 | fa1 | fa2`. Source: `f` (footage, real only) / `fa` (footage+AI, AI <= 20 %: style 1 in
   story 1, its intro = real footage + story 1's Seedance; style 2 only Seedance in the intro, vtypes.GENS). Style: 1 = story with conflict (storycraft.md), 2 = docs
   (docs-craft.md). "footage" / "footage+AI" / `f` / `fa` without a digit = style 1, never re-asked; region amazon (jungle, Congo too) / africa (desert,
   savanna) / frozen (snow, ice, high mountains, polar; old name himalaya); runtime >= 25 min, the user's choice;
   narrator `en` (English) or `es` (Spanish), only these two. Whatever the user's words leave open (language included:
   never assume en) -> one AskUserQuestion for it, never re-asked per phase. Any type with any region. Then `.venv/Scripts/python.exe -m
   dvr_cowork profile stories --minutes N --type f1|f2|fa1|fa2`: style 1 = the story options (count + minutes each, intro 30–75 s); style 2 = only the budget (`body_min`, intro 80–100 s; chapters free, docs-craft.md "Chapter length"); both: `range` (natural policy: N is nominal, "1h" = 60–90 min, "2h" = 120–180 min); write to its `aim_min` (1h = 66 min: the measured narrator + the cut shrink a film 20–50 s), a planned end under nominal x 1.05 (1h: 63:00) is a build ERROR; `--exact` only for "exact N". `target:`
   = the user's words as said ("60", "1h"; "exact 60", "55-70", "max 70" only when they say so); the scenes end where
   the story ends (build checks the range; a :00 end gets its last shot 2–9 s longer by itself, not reported), never padded / cut to N; the card says the runtime.
2. **Trends, one research pack** (plan 2026-11-20: one collection per niche, no duplicate trend calls):
   `.venv/Scripts/python.exe -m dvr_cowork.youtube_research pack --preset <amazon|africa>-wildlife`
   (reused 6 h: 0 requests; prints `pack_id`, ≤ 12 items). Read only the digests;
   trends steer species pairing, setting, title angle — never copy a plot, wording or footage. Note `pack_id` + the
   2–3 proof links in the film's handoff line, never the raw list.
3. **Three options** per film, strongest by trend evidence; short text card each + one AskUserQuestion (free text =
   own idea). **Vietnamese for the user** (user 2026-11-26): every en/es title or question in a card, a question label
   or an option label is followed by its Vietnamese (`El último charco (Vũng nước cuối cùng)`); card prose and
   option descriptions are Vietnamese. Every card: 1–2 trend proofs (title, views, link; views/day only when the pack
   says metrics approved).
   - style 1: + stories n × min (`profile stories`, the recommended option unless the idea needs another). Format (1)
     central question. Card: the question · story names · Story 1 (species, goal, first attack, action passages).
     4th choice "Multi-story (Claude tự làm)": no card; Claude designs every story (format (2)), plan shown in step 4.
   - style 2 (docs-craft.md "Subject"): the 3 cards are 3 different subject kinds unless the user named one; avoid the
     channel's recent kinds (`grep -H "^subject:" .work/doc_edit/*/four_files.src.md`). Card: kind · main content ·
     chapters (kind + one sentence each) · species + real clip counts (`plan.py --species <sp> --region <r>`) · 1–2 sources.
4. **Changes?** One AskUserQuestion with the pick's facts (cast + counts, runtime, style 1 stories n × min + format / style 2 kind + chapters; Vietnamese as in step 3): "Giữ nguyên, viết luôn" / "Đổi dàn nhân vật" / free text. The last question:
   then write, no more asks.

Make a **cuttable film**: every second of the runtime has a planned shot, the transcript is voiced line by line (Genmax, step 6b), the Vietnamese runs on the same onsets, and the plan feeds doc-edit. Narration is otherwise forbidden in this
project (CLAUDE.md); the user made this skill the single exception (2026-10-30). Nothing else may change these files.

All four files are **generated** by `scripts/build_four_files.py` from one source file, so they cannot contradict each
other. Work only in the source; never hand-edit or even open the generated files (≈120 KB each) — the build prints
everything you need.

| What | Path |
| --- | --- |
| Source of truth (story, EN/VI lines, shots, pins) | `.work\doc_edit\<key>\four_files.src.md` (`<key>` = `<video>__Chann_N` when the name is in 2+ channels, else `<video>`; `dvr_cowork/videokey.py`) |
| Four outputs (the only .md files there) | `D:\Chann_<n>_<name>\<video>\audios\` |
| Narrator audio (the user's, job D) | `…\audios\mp3\1.mp3 … N.mp3` (one per transcript line) → `durations.json` next to the source after conform |

Scripts (run with `.venv\Scripts\python.exe`, from the workspace root):
`build_four_files.py SRC OUT [--check | --report | --mp3 DIR | --selftest]`, `check_refs.py DOI… ["query"] [--abstract]` and
`new_video.py CHANN:TYPE… [--date DDMMYY] [--apply | --selftest]`.

## Pick the job

**A. Conform to audio** ("có mp3 rồi", "căn lại timestamp"): no reading, no writing — run
`build_four_files.py <src> <audios> --mp3 <audios>\mp3`. It keeps the cut map and pinned onsets, re-times the rest,
rebuilds, re-runs the validator. If it stops on a block that no longer fits, split that line in the source (EN + VI)
or move its pin, rebuild. Report the PASS line and any onset that moved past its scene's hooks (`--report`).

**B. Revise / upgrade an existing film** (keep every line byte-identical unless the user asks): read
[production.md](references/production.md), `--report` for the timing table, edit the source with Edit (a rewritten
EN line: rewrite its VI yourself as in C 4b), `--check`, build. Prove the narration did not change: `cmp` old/new transcript.md and diff the timestamp text with onsets
stripped. A film without a source file: rebuild one from its transcript + timestamp first (scenes = blank-line groups).

**C. New film(s):** the user writes `/create-doc-mov Chann1 fa2 <topic> 60p es, Chann2 f1 <topic> 30p en` (footage / footage+AI = style 1).
Per film take channel number, type, region (from the topic; Congo = amazon), runtime in minutes and narrator language
(en / es); ask if any is unclear (step 1).
Name + create the folders in one call: `scripts\new_video.py 1:fa2:en:africa 2:f1:es:africa` (dry run:
`<f1|f2|fa1|fa2>_<en|es>_<region>_DDMMYY_<n>`, the digit always written; each channel numbers its own day over every type, n = 1 + that channel's highest n
today; all films of the day share the day project `vid_DDMMYY`; one film per channel per call), then the same with
`--apply` (creates `<video>\audios` + `.work\doc_edit\<key>`, prints OK; a name shared by 2+ channels -> `<key>` =
`<video>__Chann_N`, which doc-edit's `video_key` finds).
Set `target: <the user's words>` and `lang: en|es` in the source header (no `lang:` = en; es -> `_Screenplay_ES` /
`_Timestamp_ES_VI` with `## Spanish`, production.md). Several films = write them one after another, each through steps 1–6,
each film's summary (step 7) posted as it finishes, no wait for "ok". For every film:
1. Read production.md and the style's craft (`profile context <video> --phase author` -> `craft`): style 2
   [docs-craft.md](references/docs-craft.md) (no format question; research (step 2) before the chapters, then the
   outline with each chapter's minutes + the reason; intro, chapters, voice, pictures, ending all there). Style 1
   [storycraft.md](references/storycraft.md), format (user 2026-11-03; not given -> ask): **(1) central question** (each story answers a part) or **(2) multi-story** (linked or not, each its own question +
   ending). Story count and minutes = the option picked from `profile stories` (scene ids `k.x` = story k, `0.x`
   intro; build warns on another count unless a `stories_reason:` header line says why). Intro (storycraft.md
   "Intro"; build's intro contract): 30–75 s, only Story 1, opening form + question + CTA last, ≥ 90 % Story 1
   shots. Story 1
   the longest, opens on new information linked to the intro, action within its first 30 s, a first event before
   03:00; intro + Story 1 mostly strong motion shots; no slow motion in shot text (feeds AI prompts),
   animals always moving (storycraft.md "Motion").
2. Research: `check_refs.py` every DOI (and `--abstract` when a sentence carries a number). Say only what the source
   supports; write each source's limit in SP_HEAD; style 2: each fact also a `fact: claim -- source -- limit` line in its scene. No thoughts, kinship, kills or "deciding" without evidence.
3. Cast bible (male / female / young, markers, continuity limit, one-line metaphor).
4. Write the source: scenes, `EN ||` lines (the narration in `lang`; es = written natively in neutral Latin-American
   Spanish, never translated from an English draft, same craft rules; VI may stay empty while drafting, step 4b),
   then the shot list of every
   scene, pins, `need:` MUST / ALT / PENDING, alternates (EN; their VI by hand) for uncertain outcomes. Draft lines
   first and use `--report` to see where the voice falls before writing shots; write `{{shot:…}}` placeholders
   instead of typed times.
   4b. **Vietnamese by Claude** (user 2026-11-05: no Gemini, no translation script): once the EN lines are final,
   write every VI yourself, as the second field of each `>` line (`> EN || VI || weight || pin`; never touch EN,
   weight or pin; es film: VI translates the Spanish line). Shots, BIBLE and plan prose stay English for every
   language (doc-edit and the AI prompts read them). Fix one Vietnamese name per species + place of the BIBLE first (e.g. `spectacled caiman` = "cá sấu
   caiman kính") and use it on every line. Check: meaning complete, young = "con non / chim non" of the right animal,
   pronouns of the bible's sex, spelling and diacritics, the narrator's calm tone, every VI line carries a
   Vietnamese word (a bare place name like "Serengeti, Tanzania." fails the gate: "Đồng cỏ Serengeti, Tanzania.").
5. `--check` until there are no ERRORs or WARNs, then build (the validator runs inside the build; it must PASS).
6. Organize: `<video>\audios` must hold exactly the four `.md` files (one glob per film). A copy that landed anywhere
   else (workspace, `.work`, another video) is moved in with Python `Path` and checked after; never overwrite one there.
6b. **Voice by Genmax** (user 2026-12-17: every film, no extra ask): `scripts/genmax_voice.py <audios> --dry-run`, then
   the same without it (run_in_background; config.toml `[genmax]`, voice = the folder language's default or `--voice`,
   input/HUONG_DAN_GENMAX_VOICE.md). It ends `OK | n/n mp3, credits X` -> the summary (step 7) carries that line; `NOT
   DONE` / 402 -> report the failed lines, never retry them the same way. Several films: one call, all audios folders.
7. **Summary, no stop** (user 2026-11-24). Post the short summary below — the user reviews the intro and Story 1 (user
   2026-10-30); the other stories get only their names (style 1; style 2: one line per chapter) — from the source you wrote, never by opening the generated
   files, then go straight on to the next film (stop only after the last one). Changes the user asks for later = job B, rebuild,
   summary again (a rewritten line: delete only its N.mp3, rerun 6b with `--lines N-N`). Job D starts on the user's word.

   ```
   **<video>** · Chann_<n> · <code · source · style, e.g. fa2 · footage+AI · docs> · <runtime mm:ss> (asked <target>) · <en|es> — <title>
   Intro 00:00–<mm:ss> (form <n>): 2–3 lines (what is seen + the question)
   style 1: Story 1: X/Y shots · stories n × min · Story 1 (mm:ss–mm:ss): 3–5 short beat lines (link to the intro, who,
            first event at mm:ss, outcome) · Sau đó: Story 2 <name> · Story 3 <name> · …
   style 2: subject <kind> · per chapter one line: <kind> · content · mm:ss length · takeaway · <n> fact: lines · what is uncertain
   <lines> dòng · voice <x> % · Genmax: <n>/<n> mp3, <credits> credit (voice <name>) · MUST/PENDING: …
   File: [Screenplay](…) · [transcript](…) · [Timestamp](…) · [Visual_Edit_Plan](…)
   ```

**D. Edit after voice** (`audios\mp3\1.mp3 … N.mp3` from step 6b or the user):
1. Count check: N mp3 = nonblank lines of transcript.md; a mismatch -> tell the user which, stop.
2. Job A (conform the four files to the real mp3), PASS.
3. Invoke `/doc-edit <audios> <region>` with exactly those films' audios folders (2 films = one call, both folders),
   region = the folder name's (`fa2_en_africa_…` = africa; old names: `himalaya_*` = frozen, `congo_*` = amazon). doc-edit's
   own rules then apply (fa1 stops after the prompts, fa2 after its intro Seedance blocks, CLAUDE.md rule 11; f1 / f2 have no prompts).

Finish every job with one line in `.work\knowledge\handoffs\current.md` and a short Vietnamese summary: file links,
line/word count, voice share, MUST / PENDING scenes, planned vs conformed.

## Channel conventions (the plans encode them)

- Narrator rate: build plans at the measured rate of that language + channel voice (conformed films record it in the
  duration manifest), else 150 wpm; `--wpm` overrides. Density = the pacing policy (plan_2, config `[pacing]`, the
  build's `- Pacing` lines; gap = real speech end -> next start): intro 45–70 % voice, blocks ~8–18 s, gaps 2–5 s
  (review > 8 s); opening to 05:00 45–70 %, gaps ≤ 6 s; body 30–75 % in local windows, blocks ~12–30 s, gaps ≤ 7 s
  (scene `beat: action | transition | aftermath` ≤ 9–10 s). Build caps each gap there; leftover time becomes one rest
  at the scene end that the report flags. A longer silent stretch only with scene `visual_only: <why>` (action that
  tells itself, a reveal). Narration adds what the picture cannot (context, cause, stakes, meaning), never describes
  the motion on screen. Fix every intro / opening REVIEW before the film counts as written (more or longer blocks on
  the beat, re-pin, a shorter scene, or `visual_only`); body REVIEW: real holes only. Never add lines only for a number.
- Style 2 intro: docs-craft.md "Intro".
- Style 1 intro 30–75 s (user 2026-12-14; opener as 2026-11-06): doc-edit opens on black + a string riser into an impact
  (~0:01; not in the source); on the hit the first shot (an epic wide: place, sun, sky) and the strong intro track
  (tense, heavy drums); the narrator from 00:03.6 (the source's first line at 00:00.6, vo-sync shifts it); then Story 1
  highlights at 136–150 % (other frames than their story shots, no kill), the question, the CTA, a calm last shot or
  two — placed by this intro's own length; the music ends with the intro. To black on the last intro shot, 0.6 s
  black slug, Story 1's first shot fades in. doc-edit fits the real track later.
- Ending, measured from the film's own end E (where the story ends, not N): last line ends by E − 0:28 (`vend:`),
  ~8 s silent final wide, the last 20 s an end-screen zone of moving shots, fade out. Style 1 stories: `profile stories --minutes N`.
- Plan tracks: A2 narrator, A3/A4 ambience, A5 natural, A6 music, A7/A8 SFX (Resolve timeline: A5→A6, A6→A7,
  A7/A8→A8/A9; A1 = CLAUDE.md rule 1).
- Screenplay beats `**NNN · mm:ss.s–mm:ss.s**` + `*Narrator:*` lines are what doc-edit `story.py brief` reads.
