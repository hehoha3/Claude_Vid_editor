# f_ films: docs intro, one-pass plan + place, dissolves, species voices (2026-12-16)

## Intent
f_ (footage) films become calm, academic documentaries. fa_ stays exactly as it is.
User words (2026-12-16): intro ~1:30 that sets up the problem, poses the film's question, a short CTA; narration
academic (real facts / events, explained mysteries, short related true stories, useful facts; books in
`input/books`); shots need only the right or a similar species and good space / landscape; sound matters more than
in fa_. `/doc-edit <f_ folder>` = plan + place, no V1 gap, no generated video, no after-gen-vid / fill-THIEU; report
the weak slots. Video from 0:00, no gap between intro and stories, fade from black on the first shot and to black on
the last only, Cross Dissolve on every V1 cut. Africa first.

## Decisions (user)
- Intro picture: the whole film (any story), no outcome shown, never two animals cut as one.
- Intro rhythm: docs, slow, on the narrator; shots 3-8 s; mystery / wonder music under the voice.
- Intro length 80-100 s, aim 90 (build errors outside).
- No prompts / Seedance / AI for f_; every slot filled by the plan (fill-THIEU tiers incl. last resort).
- Suno sounds: generate and download without asking (Africa).

## Approach (one sensible way: refactor the existing owners, no second pipeline)
1. `vtypes.INTRO` table per type replaces the fa_-only intro constants: range, aim, story-1 share, style
   (`trailer` fa_ / `docs` f_), intro shot bounds. `intro_ok`, `intro_mix`, `stories`, `shot_lim` take the type.
   fa_ numbers unchanged (30-75 s, aim 50, >= 90 % Story 1, 1.2-6 s).
2. plan.py: a footage film (AI cap 0) runs the fill tiers (`--sub-broad` behaviour) by itself; a docs intro skips
   the trailer passes (beat snap / split, landscape outro + black gap, highlights at 136-150 %).
3. intro.py: style `docs` = candidates from `music/BiAn_KhamPha`, no impact / black, no drum / driving filter,
   quiet-start tracks first.
4. place.py `black_fades()` (the one owner of V1 joins, also run before render): f_ = 2 edge fades + Cross Dissolve
   (12 frames, center, fallback left / right) on every touching cut, idempotent.
5. build_four_files `intro_check` / `shot_bounds` by type.
6. Audio: library gap filled with Suno Sounds (Africa), each take judged by Suno `audio-listen` (realism >= 7),
   files in `D:\Audio_lib\Nature_sound\<species>\`; plan.py ANIMALS / KIN get the new species and lose wrong kin
   (ostrich took bird song, jackal took wild-dog calls, zebra horse calls).
7. Docs: storycraft (f_ intro + academic voice + book research), doc-edit flow (f_ new-video path), CLAUDE.md.

Rejected: a separate f_ intro / place pipeline (stacked code); docs only (build refuses > 75 s, plan cuts trailer
style, V1 gets black gaps).

## Calls I made (user may correct)
- f_ opening has no black + riser -> impact: the picture fades in from black at 0:00 under the mystery music.
- f_ flow runs `reframe.py --fill-only --apply` after place (top/bottom bars -> light zoom; fa_ gets it in
  after-gen-vid).
- Dissolve 12 frames (0.5 s at 24 fps).
- No Suno voice where takes failed (lion / hyena / leopard growl, giraffe): Suno turns "growl / low" prompts into
  drones.
- Intro pacing (narrator coverage) keeps the existing REVIEW bands.

## Non-goals
amazon / frozen sounds; fa_ changes; colour (still `/doc-edit color`).
