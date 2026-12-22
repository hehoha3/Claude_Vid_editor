# Edit grammar (doc-edit plan)

## Story first
Film -> story -> beat -> shots -> footage. First: what the film asks, the story's place / season / cast / outcome, the
beat's job; narrator nouns last. Conflicts: `screenplay boundaries > what the footage visibly shows > subject + event
continuity > beat intent > narrator words > beauty`. Story truth = filter tokens (machine-checked, score never rescues):
- cast: `sex=female` (lioness, mother) / `age=young` (calf, cub) on every line of that animal; other sex / age refused;
  unseen sex max WEAK + "kiểm tra".
- state: stalk / hunt / run / fight line never takes a rest / sleep-only clip; `xact=rest,sleep,eat` for more.
- outcome: catch / kill / carcass refused unless `out=kill` (kill on screen per screenplay) or `act=eat` (meal at
  another time). Near miss / hidden / unknown end = no `out`.
- place / time: `# STORY n m:ss no=river,crocodile` = what that story never shows.
- identity: each story's animal is representative unless the screenplay says same one; no match cut / reused clip
  claiming a later story's animal is the earlier one.
- no fitting clip = THIẾU (row + red marker list refusals: `loại: sex 8, kill 2`); fix the filter only if the refusal
  was wrong, never loosen it to fill.

## Shots
- Impact: if intro.py picked one, plan.py puts black 0:00 -> the hit (~1 s, GFX, A9 riser -> impact); opener cuts in on
  the hit with intro music; narrator still at 0:03.6.
- Opener: narrator at 0:03.6; plan.py puts one epic shot alone on 0:00 -> sentence 1 (landscape / sun / wide sky:
  default `sp=none size=wide,aerial`); ## 1's beds / music start under it. Rare character open:
  `# OPENER Cận mắt báo đốm | real | sp=jaguar size=extreme_close` (face / eye / mouth; no zoom unless real-lens look).
  Forms below start after it; ## 1 needs no own landscape.
- `# OPENING landscape|action` (default landscape). `landscape`: `sp=none size=wide|aerial`, `real` preferred, 3-4 s,
  longer than every other intro shot. `action`: first shot = real event (`sp=<animal>` +
  `act=run|fight|attack|hunt|stalk|jump`); a wide / medium / aerial placing the animal within 20 s. plan.py rejects
  else. GFX title before either OK.
- Per story same individuals, positions, travel direction, setting. Beat order: establishing -> subject ->
  object/reaction -> atmosphere -> payoff. Change size between adjacent shots; keep screen direction; day/night + light
  match sentence and screenplay time.
- Picture shows what the sentence names (species, count, action); abstract sentence -> main character in its habitat,
  not scenery. Picture + narrator give the gist together; shots stay on the sentence's subject and action. Side shots
  in pauses (VO ● empty) or under scenic sentences.
- Story opens wide (where, who), then closes in; new character alone, clearly framed, before interacting. Cause before
  effect: predator sees -> stalks -> prey reacts -> strike -> outcome.
- THIẾU beats a wrong animal; plan.py never puts a side shot fallback under narration.

## Opening (intro style 1 30-75 s, style 2 80-100 s) and story 1: the hook
fa1 / fa2 (user 2026-12-20): >= 90 % of the intro's picture shots are AI clips of Story 1's highlights (Seedance, then
Muse; plan.py intro_ai). Style 2 docs intro (user 2026-12-16; opening feeling: docs-craft.md "Intro"): black 0:00 -> 1 s (no riser / impact), the opener fades in, mystery / wonder
music under the voice, one shot per thought (1.5-6 s, real speed; plan.py skips beat snaps and highlights), animals of
any story in f2, Story 1 in fa2 (each line names its own; never an outcome, never two animals as one), the problem -> facts -> the film's
question -> CTA, then the style 1 ending: landscape outro to black, black gap, Story 1 from black (user 2026-12-17;
the 4 black fades, the other V1 cuts Cross Dissolves). The
rest of this section is the style 1 trailer. Style 2 writes three `# HOOK` lines instead (plan.py checks only that one exists):
`# HOOK form: docs   subject: <kind>   question: <guiding question>` / `# HOOK facts: <1-2 facts of the intro>` /
`# HOOK never: an outcome, a kill`.
Biome tuning: `references/biome-story-pacing.md`. Headers (optional): `# INTRO m:ss` (new films style 1 0:30-1:15 / style 2 1:20-1:40, user
2026-12-14; parse still takes 0:15-2:00 for old specs, plan.py flags it; > 0:30 needs >= 50% of intro on `[tag]`
shots), `# OPENING action`, `# BIOME savanna|rainforest`, `# FAST_UNTIL m:ss` (cue for hook + first two stories, no
cut-rate rule), `# STORY n m:ss` (rising, inside END, STORY 1 at/after INTRO, never inside a voice cue; plan.py's
Story 1 / Other count needs them), `# TURN` under a `## N` where advantage really changes. Intro = stay or leave;
story 1 = finish or not. Before intro shot lines write `# HOOK` lines atop part 01 (else `hook blueprint: MISSING`
for intro > 0:30):

    # HOOK form: <the screenplay's 0.1 form:>   promise: the question Story 1 sets up (before the CTA)
    # HOOK anchor: herd > mother > calf          vulnerable: the calf, slow legs
    # HOOK threats: lioness > Mara water (Story 1's own, rising)
    # HOOK motif: herd moving, the gap         reset: Story 1 opens on its link:, new information
    # HOOK never: a kill, Story 1's result, Story 2+

Form = the screenplay's `form:` (storycraft.md: peak -> cause, danger coming, simple goal, unresolved reversal, odd
detail, two pressures, or another true one). Every form: only Story 1 material (>= 90 % of picture shots, `ceil(0.9 N)`;
the <= 10 % other-story shots are motif matches only: same species / behaviour / place, a light / scale / bed break
between, never narrated, never two individuals as one or two hunts as one chase); one event read cause -> reaction ->
risk -> question; each shot matches its line (species, count, action, distance, direction, light, visible result).
Screenplay events win over the clock (contact at 0:38 stays 0:38). End on the question, then the CTA (last line), calm
shot(s), fade; story 1 starts on its `reset` / `link:`. The opener (0:00 black + riser -> impact -> epic first shot,
narrator from 0:03.6) never changes unless the user asks. Beats scale with the intro's length L (no fixed clock):
disturbance begun ~first 15 % (VO one risk line) · geography (both sides, obstacle, way out) to ~35 % · one continuous
escalation to ~65 % (VO silent on the clearest contact) · reversal / near result to ~80 % · question, CTA, calm out.
- `# INTRO` = micro-story's first beat, not scenery: landscape, then threat on tagged shots by ~0:10-0:15; max 1-2 side
  shots. A7 cue (tense / epic) on its first shot; plan.py snaps intro cuts (hit B3+ within 0.45 s, else bar, else beat
  within 0.25 s; `intro beat:` line): vary durations (short on build, big image on big hit).
- `action` opening at the conflict: step back with a clear transition (no fake continuous take); placing wide by 10-20
  s. Slow motion only from real high-fps frames that help reading; also once at normal speed.
- Highlights: `highlights()` gives each animal intro shot other frames (never an overlapping range) of a later OK
  story shot, same species: Story 1 first at any distance (no 5 min gap), chase / fight first, line's `no=` / `sex=` /
  `age=`, no carcass / meal / kill, at 136-150 %; a later story's only inside the 10 %; scenery keeps its clip; plan.md
  `★#<slot>`; line `intro sources Story 1: X/Y, Other: Z/Y` + `duyệt` shots. Intro-only re-cut: delete V1/A1 before
  the intro end (user yes, backup), then `place.py <video> --fill --until <intro end s>` (plan.py's `intro` line). `split_intro()` cuts animal intro shots over 6 s
  into 1.5-6 s pieces on hits / bars / beats. No Story 1 footage -> own pick or THIẾU (Seedance / Muse for fa1 / fa2; no related / other
  species, never another story for the count).
- Action zone: all intro shots but first `HL_HEAD` = 5 (set-up, 3-7) and last `HL_TAIL` = 2 (outro landscapes) show a
  chase / fight / climax of the line's species (later story shots or library clips with it as main species; chase /
  fight first, then tense / dramatic; clip <= 3x, other frames, >= 8 s apart); the line's calm act (look / rest, calm
  footage elsewhere) and a "4. AI_roll" pick yield. `# ACTION 0:29-1:21` = zone as time window; only the intro's own animals
  in frame (no zebra / warthog / wildebeest prey). Line `intro highlights:` = `action zone: N chase/fight + M tense of K`.
  Few action clips -> more lion / predator lines in the zone, or prompts.
- `intro_outro()`: last 4 s before intro music end = one landscape fading to black (1.5 s, place.py `SetFades`); story
  1's first shot (landscape, sp=none) starts 0.6 s after music end (black, story 1's bed pre-laps on A5), fades in 2.5
  s. Later intro shots dropped (their A7 'off' too). Intro A7 plays from file start (a 34-frame head trim broke beats).
- One narration-free stretch with real movement sound. Test muted (geography) and eyes closed (sound). plan.py's hook
  output is a hypothesis, not a retention KPI.
- Hook QC in the reply first: what does the viewer understand / want at 1:30 (`promise`)? Misleading on individual,
  place, hunt result or time order = hard fail: re-plan or THIẾU.
- Hard reject: wrong species / forest, action not visible, facing directions that cannot cut, count change without
  bridge, AI anatomy errors / bodies passing through things. No gore, no holding on biting; violence needs a story role.
- No chase / fight footage -> approach, alarm, retreat or contested resource; the action as THIẾU; never a stand-in.
- VO-free windows: decisive movement on character shots, never side shots. One quiet reaction (3.5-5 s) after each result.
- Sound: A6 first, music rises as danger turns, drops only where the contact should be heard; A8/A9 on advantage
  changes, not every cut.
- Mute test from plan.md texts: at 0:30, 1:00, 1:30 a stranger names subject, obstacle, event, outcome, what is open.
  "Many animals fighting" -> reorder, add a positioning wide, or drop an encounter.
- Style 1 Story 1 (~6 min): protagonist, goal, obstacle, place, action, result, consequence each visible; side shots only as
  cutaways in pauses; quiet beat before each escalation; ends on a visible result (catch, escape, loss, young safe) on
  a long aftermath shot, never a scenery fade.
- Style 2 body (docs-craft.md): every shot proves the sentence over it (species, behaviour, place, scale). Order per
  point: whole view -> behaviour -> the detail that explains it -> result. After a hard idea, one long shot with
  natural sound. A hunt only as evidence of a point.

## Visual thinking
Per sentence: tone (calm / tense / urgent) -> focal point (eyes, paw, water surface, coil) -> light; then text + filter.
- Scale ladder: `size=aerial,wide` -> `medium` -> `close_up` -> impact (not always all four). Strike from medium /
  wide; `extreme_close` (claws, teeth) only as accent when footage has it.
- `ang`: `low` = power / menace; `top_down` (or `aerial`) = vastness, loneliness; `high` = vulnerability; `eye` =
  intimacy, animal's POV.
- Viewer knows first: hidden threat -> hero unaware -> strike.
- Stillness before strike: one hold 2.5-4 s (`cam=static`, eyes locked, crouch), then short cuts.
- Standoff, no fight: alternating eye close-ups 2.5-4 s, then the one backing off in a medium; no hit SXF.
- Reversal: earlier `ang=low` hero shots pay off as `ang=high` / tight and trapped; `ang=low` again when fighting back.
- Dark animals (black jaguar, panther): dappled light, body out of shadow (`kw=shadow` / `kw=sunlight`); never flat light
  for the hero's intro.

## Rhythm
Length follows emotion, never a metronome. With a beat sheet (new-video.md B2) `story.py expand` applies this and
"Sound that moves the viewer"; raw beats by hand. Range, every film (`vtypes.SHOT` / `INTRO_SHOT`, user 2026-12-20):
**intro 1.5-6 s**, **body 3-12 s** (let the action finish in frame); style 1 cuts the shorter half of the range (tension),
style 2 the longer half (observation).
- Short (3-4 s; intro 1.5-2.5 s): tension, chase, fight, reactions, lists ("ăn quả, bắt côn trùng..."); shrink as
  tension rises (body 5.0 -> 4.0 -> 3.4 -> 3.0, intro 3.0 -> 2.2 -> 1.6), then release.
- Medium (5-8 s; intro 2.5-4 s): ordinary narration.
- Long (9-12 s; intro 4-6 s): new place, majestic / calm, emotional beat, reveal, payoff; the shot after a climax is long.
- Uneven splits: 3.8 + 1.7 + 2.3, not 2.6 + 2.6 + 2.6. Pause > 12 s = short sequence.
- plan.py (per slot): errors body < 2 / > 15 s, intro < 1 / > 8 s; warns outside the range and 4 in a
  row within 0.4 s; no film quota. Reply: per
  chapter (HOOK / STORY n: shots, <=2 s and >=3.5 s share, side time, THIẾU, `# TURN`s); judge by job: action fast,
  waiting / consequence hold.

## Side shots
Side shot = footage whose `need` has no main-character `[tag]` (scenery, birds, insects, frog, friendly non-main species).
- Intro not counted. After it: <= 30% of footage time per video, clearly less than characters' time per story.
- Runs: 1 = cutaway (usual); 2 = diversity beat / pause ~4-7 s; 3 = only at story / location transition or pause > ~7 s,
  max once per ~5 min; never 4. Fit to time (not 3 in a 4 s pause, not 1 across 10 s).
- At transitions / quiet moments, not mid hunt; vary kinds (one landscape + one creature, not three landscapes).
- plan.py rejects share / run breaks; THIẾU fallback adds side shots only in budget, runs <= 2.

## Source
- Default `any` (real when it fits OK, else AI). `ai` only for what real cannot have (two species in frame, specific
  interaction); `real` when AI would hurt (hero wide, aerial). Real next to AI fine; keep the individual's look.
- Reuse: clips on the timeline (older ledgers: + "Open") of the last 6 checked videos of the workspace never in the
  first 15:00, after it any clip under in-video limits. Clip on 0:00-15:00 of the last 9 channel videos (ledger
  `open15`) never before 30:00, loses to fresh after.
- AI <= 20 % of footage time, every region, fa1 and fa2 alike (user 2026-12-20): the intro >= 90 % AI (Seedance <= 66 s, then Muse), <= 42 Muse clips in story 1 (+ the intro's Seedance clips where they fit), the rest real footage; f1 / f2 none (plan.py AI_MAX / vtypes.ai_max, open_ok;
  timeline order, then real only). AI clip on 42 videos (all channels) never planned again (ledger `retire` ->
  `.work/scripts/retire_ai_<date>.ps1`, user runs with -Apply).
- In one video: clip <= 6 slots, >= 90 s apart, other part first; a frame max 3 times, >= 5 min apart (plan.md ↻n,
  `=frame`); fresh wins at similar fit.
- `vary` (place.py applies, plan.md ⏱ / 🔍): real > 25 fps plays at 24/fps (30 fps = 80 %) except strikes and hook;
  true slow motion (<= 50 %, 50/60 fps) only on calm holds >= 3 s, one per 20 s; aerial scenery every 2nd at 120 %.
  Punch-in 1.12-1.25 on 4K, never close-ups: every other reuse, every same-frame repeat, every 5th fresh shot.
- `GFX` = black / title / map, no footage.

## Shot text (`need`)
Vietnamese, one line: subject + action + size + setting + light; doubles as the THIẾU note, so enough to generate /
shoot it. Main characters (and the predator / prey driving a story) carry a header tag (`[D]` duiker, `[GC]` golden
cat) on every shot; untagged footage = side shot.

## Filter column (matched by plan.py against the vision tags, no tokens)
`k=v1,v2`, `_` = space. Hard: `sp`, night/not-night; rest ranks. 2-4 tokens per shot (truth tokens extra, on every
line of that animal); over-filtering -> WEAK.
- `sp` lowercase singular (`sp=golden_cat`, `sp=elephant`); `sp=none` = no animal. Missing species -> THIẾU.
- `act`: walk look none rest perch eat swim fly run call climb groom drink play hang sleep stalk hide carry_young
  jump feed fight attack chase catch (hunt = chase or catch; hide <-> stalk match). Clips with `phase` cut at the act.
- dur `12x4 same` / `*x3 same` = consecutive parts of ONE clip (stalk -> lunge -> miss, plan.md ⛓); too short ->
  separate picks, which are `illustrative`, never a claimed take. Use where one event is claimed.
- `size`: extreme_close close_up medium wide aerial · `light`: day golden dusk night
- `set`: forest forest_floor canopy river undergrowth riverbank sky swamp grassland rock underwater lake mountain
  waterfall cave village
- `mood`: calm majestic dramatic eerie playful tense · `cam`: static moving · `dir`: left right toward away none
- `ang`: eye low high top_down · `count`: one two few many none · `kw`: English caption words (`kw=fallen_log,mist`)
- `no=<species or caption word>` hard-excludes (`no=jaguar,caiman` stops multi-species AI clips leaking between
  stories; `no=autumn,conifer` keeps temperate scenery out). Pin fragments: no `_` (= space).
- `pin=<path fragment>` forces a clip; `pin=none` forces THIẾU.
- Truth (hard): `sex=female|male`, `age=young|adult`, `xact=<actions>`, `out=kill`; `# STORY n m:ss no=...` = story-wide `no=`.
- Within a sentence a moving subject (`act` run / walk / hunt / swim...) keeps the previous `dir` (opposite costs
  0.15); write `dir=` only where the screenplay fixes it.

## Audio column (track layout in SKILL.md; never A2)
`A<n>=kw1,kw2`, English keywords matched against audio file / folder names. Empty = nothing new.
- A3 (or A4): bed change (`A3=forest`, `A3=night,crickets`), crossfades A3/A4 by itself until the next A3; only at
  location / time-of-day change (`A3=night,insects` at dusk).
- A5: layer (`A5=water`, `A5=rain`, `A5=wind`) until next A5 or `A5=off`; water / rain on screen.
- A6: on-screen natural sound, this slot only (`A6=birds`, `A6=leaves`); on every action with a sound (breathing on
  close-up, footsteps / rustle, lapping, bite / bone, splash, wings, a voice). Dense in both types (user 2026-12-15):
  `story.py` writes one on most animal shots, >= 4 s apart, the same sound again >= 8 s later, side shots with an
  animal too. Only what a microphone there would hear: `act=call` = the species' voice at any distance; foley only on
  close_up / medium; a wide shot only running (`count=few|many` -> `herd`, one animal -> `footsteps`); a predator
  fight `growl`, hoofed rivals `footsteps`; aerial none (the beds carry it).
  Frozen keeps its own A6 (wind / story-edge birds).
- A7: music once from this slot until next A7, `A7=off` or file end. Moods: `calm` (gentle, peaceful),
  `neutral`/`observe`, `mystery`/`wonder`/`explore`, `tense`/`danger`/`stalk`, `chase`/`action`/`epic` (Epidemic /
  Suno in D:\Audio_lib\music by mood folder; Epidemic on Chann_2 / 4 only) + older `tense`. Folder `opening` reserved (formerly "Open"), never used here.
- A8/A9: SFX at slot start (`A8=branch,snap`, `A8=thunder`); busy A8 -> A9.
- Keywords (others = audio THIẾU): beds `forest`, `birds`, `insects`, `crickets`, `night`, `water`, `stream`, `rain`,
  `wind`, `thunder`, `fire`; foley `breathing`, `growl`, `attack`, `footsteps`, `run`, `grass`, `rustle`, `drinking`,
  `lapping`, `eating`, `bite`, `bone`, `splash`, `swim`, `underwater`, `wings`, `herd`, `call` (the slot's species
  voice: species_<animal>_call files); species `crocodile`/`caiman`, `eagle`,
  `snake`, `bird`, `big_cat` (leopard, cheetah), `lion`, `elephant`, `hyena`, `hippo`; SXF `hit`, `impact`, `whoosh`,
  `riser`, `heartbeat`, `drop`.
- A6/A8/A9 never substitute: every keyword in the file name; an animal file only for that species or a relative (KIN in
  plan.py). Else audio THIẾU in the reply (slot, timecode, sound); user downloads (rescan, re-plan) or says no -> drop
  the token.

## Sound that moves the viewer
Per story first: what to feel at start, peak, end (beat sheet emotions; expand writes cues, A3 / A5 beds stay yours).
- Music = best fit, never by use count: most mood words, then covers its span, then closest length; never the same
  track twice in a row. One A7 cue per beat (wonder, tension, chase, aftermath, resolution).
- Music under 60-85% of the film; the rest deliberate silence. plan.py picks the track lasting to the next A7; `audio:`
  line reports coverage and cues ending > 3 s early (add an A7 or move the `off`).
- Strike (style 1): `A7=off` 1-3 s before attack / reveal / fall (bed + natural only), hit on the strike slot (`A8=hit` or
  `impact`), then a calm / sad cue on the long post-climax shot. `A8=riser` 2-4 s before a peak.
- Style 2: no designed SXF (hit, impact, whoosh, riser) on A8 / A9 and no music drop before a strike (story.py expand
  adds none for style 2); natural sound carries it. Style 1 below.
- Natural sound first in every style (user 2026-12-20): ambience, animal voices, footsteps, water on A3-A6 carry the
  film. Designed SXF (A8/A9 hit, impact, riser) only where a moment truly needs it to be felt: style 1 the 0:00 riser ->
  impact and the strikes (story.py writes no whoosh); never on ordinary cuts. Natural A6 is the dense layer (Audio column).
- Species voices only from the species or a close relative named in the text (leopard/cheetah growl or attack for
  jaguar/puma, crocodile for caiman, eagle for harpy eagle); never unrelated (no lion roar on a monkey); none ->
  breathing/foley, report the voice missing.
