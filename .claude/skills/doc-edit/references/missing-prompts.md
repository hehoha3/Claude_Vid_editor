# Missing footage prompts: `/doc-edit missing-prompts` (shot director V3, user 2026-11-05)

Needs plan.json after the intro fit (new-video.md C). The user generates the clips; nothing is generated, imported or
placed here. **fa1 and fa2 alike (user 2026-12-20)**: Seedance makes the intro, Muse story 1; the body after story 1
is real footage, filled by plan.py. `missing.py` lists the Muse slots (groups) then the Seedance slots; Claude writes
`.work/doc_edit/<key>/prompts.txt` (Muse) + `seedance.txt` (Seedance), `--check` / `--write` QC both with the same gates.
Story source = `.work/doc_edit/<video>/brief_s1.md` (the brief of the intro + story 1, written by `story.py brief`;
missing -> run it), read once, never brief.md; in a new-video run this is a new D agent (new-video.md) and the
reply is SKILL.md's combined one (its part 4 = the Reply below).
Output (user 2026-11-17, no CSV any more): **`<video>/missing-prompt.txt`**, one block per prompt, blocks split by a
blank line; each block = a label line `c3v6_9 | 01:12.0 -> 01:15.5 | 5 s` (shot_id = file name to save, the
slot, clip length) + the prompt as ONE paragraph, no line break (the user pastes it as is; it already carries the
essentials: length, camera / shot size, place, light, the animal's action + direction, the shared TAIL). Nothing
else goes in the file (group, need, reason -> the reply). Muse prompts go to this file; the Seedance prompts to `seedance-prompt.txt`, same block format.
Footage+AI prompts carry no character / terrain / light locks.

## Seedance (the intro, user 2026-12-20)
plan.py `intro_ai` -> seedance.py `carve_intro` picks the slots: the intro's picture shots until >= 90 % of them are AI
(`vtypes.INTRO_AI`): the shots the beats mark `ai`, then THIẾU, WEAK, then the rest, while the clips (slot + 1 s) fit
in 66 s; seconds not needed are saved. Their blocks go to `seedance-prompt.txt`. Each shot is a Story 1 highlight
(its animal, action, place and light as Story 1 tells them; no outcome Story 1 does not show). A shot without
an animal (`sp=none`, seedance.py `LAND` camera: wide, tripod, distant): `Subject` = the phenomenon and the terrain,
`Micro` = the physical detail (snow dust, embers, sand), `Action` = how it unfolds at real speed. The event is true for
this region and season, never a named, dated event (docs-craft.md "Intro"). Ids keep their slot on every re-plan
(`keep_intro`); a paid clip is never moved. A Seedance clip also fills story 1 THIẾU slots of its group (plan.py, <= 6,
>= 20 s apart): no prompt for those.

## Muse (story 1 + the intro shots Seedance misses, user 2026-12-17 / 20)
At most 42 story 1 prompts (`vtypes.MUSE`), one per slot plan.py `muse_story1` marked: THIẾU (no library clip fits),
WEAK / FALLBACK or a line marked `ai`, 3-8 s (= Seedance's slot), under the narrator; plus one per intro shot
`intro_ai` marked (the shots the 66 s of Seedance cannot cover, a Story 1 highlight; inside the 42: story 1 gives back
its last-ranked slots). Clip = slot + 1 s up to the
whole second (min 4 s). The list names every clip: `#k tc dur -> clip | ## n need [| intro]`. "Steps" below apply:
- **The narrator decides the picture.** Read sentence `## n` in brief_s1.md (and the ones beside it) before each prompt: the clip
  shows the thing that sentence says, with its species, count, place, season and light. Style 1: the tension of the
  sentence (stalk, chase, contact) at real speed; style 2: it need not be a strong moment (an animal digging, a dry
  riverbed, a herd crossing is right when that is what is being said). Never add drama, a hunt or a fight the sentence
  does not have. A contact role only on a clip <= 6 s (`CONTACT_MAX`).
- **Every slot gets its prompt**; QC warns when a group has fewer. Fewer than 42 story 1 slots = the library had the rest: report the number,
  never pad with `## +` groups.
- **Long clips need enough action**, else the generator stretches one gesture into slow motion: 7 s = 1-2 beats, 8 s and longer 2-4
  beats in time order, each an ordinary action at real pace joined by "then" ("walks left to right through the grass, then lowers its head and
  tears off a mouthful"). An animal at rest still moves: ears, tail, breathing, a head turn.
- One clip stays on its own slot (no reuse in its group); a slot without a file gets footage at after-gen-vid.

## Prompt rules (`dvr_cowork/prompt_rules.py`, gated by `--check`)
- **Contact, no gore** (user 2026-12-14, input/plan.md): pounces that land, claws hooking a rump, jaws clamping a
  neck or muzzle, rearing and grappling, a crocodile clamping a zebra, hyenas mobbing a lioness off a kill are real
  wildlife footage: write them. An attack beat names the moment of contact and its physical effect (dust burst,
  water spray, the prey bucking, legs buckling), then the struggle goes on; the death happens off the clip. Gate
  `gore`: blood, wounds, flesh, death, a dead animal, feeding on prey / carcass, suffering.
- **Real speed, every beat** (gates `pace` + `slowmo`): each beat needs a fast verb (bolts, slams, snaps, clamps,
  hooks, tackles, bucks, thrashes, wrenches, tumbles, explodes out of the water) or two actions joined by "then";
  never slow motion, slowly, glides, soars, floats, launches upward, cinematic, BBC, majestic. A fight is a rapid
  flurry ("rear chest to chest, trade three fast heavy swipes and crash back down in one quick burst"), never one
  big rearing move stretched over the clip.
- **Natural colors** (gate `color`): the script adds "ungraded camera footage, moderate natural saturation" to the
  header; never vivid, vibrant, saturated, rich / deep colors, deep gold, punchy, HDR, teal-and-orange, graded.
- **Every animal in frame keeps moving** the whole clip (running, turning, stepping, scanning, ears / tail alive):
  no standing still, posing, waiting, resting, settling, freezing.
- **Never a silent stare-down**: no "stare / look / gaze at each other", locked eyes, face to face, stand-off.
- The script appends the same closing sentence to every prompt (moving animals, no stare, contact without blood /
  wounds / death, anatomy and count, no morphing, no cuts, no VO / music / text / logo / watermark, real-time speed):
  never write those negatives yourself.
- **`dur_s`** = the slot + 1 s, up to the whole second, **4-9 s** (user 2026-12-14, every video type and Seedance:
  4 s -> 5, 3.2 -> 5, 2 -> 4, 8 -> 9): the clip has a 1 s handle. The script computes it.
- **Quota**: one clip = one slot (user 2026-12-17 / 20); plan.py owns the count (42 story 1 + the intro's Muse) and
  the AI cap; a slot left without a prompt is filled from the library by after-gen-vid / fill-THIEU. Write story 1's
  first minutes with the most care. Never more prompts than slots in a group (QC error).

## Steps (Muse)
1. `.venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py <key>` (the work key, the video folder or its
   audios folder): Muse groups `G<n>` (character + main action, or setting + light), slots, seconds, clip count
   (= one per slot), the
   story sentences (`## n`), `others there` (the other characters' footage status in those sentences), `truth`
   (sex / age / out of its slots) and `refused in library` (what plan.py's story rules turned down). Each clip line
   `#k tc dur -> clip` = prompt k, its length decides the beat count.
2. Per group, think before writing (the brief entries of its `## n` and the ones around them, never a lone sentence;
   from brief_s1.md, never the screenplay file):
   - **Event**: pursuit / escape / ambush / charge / strike / reaction / travel / rest...; actors with role
     (predator, prey, bystander), goal, cause, visible effect, urgency; species, count, marks, light, time of day
     and geography from the screenplay continuity bible. Never invent animals, counts, injuries or a new
     predator-prey relation.
   - **Action graph** (pursuit): predator advances/accelerates + prey escapes/accelerates; optional
     relationship wide, obstacle/reaction, aftermath only if narration and time support them.
   - **Coverage**: generate only what is truly missing. `others there` shows the hunter OK -> write only the prey
     clips (and the other way round). Budget = the group's slot count, each clip its own role / framing; budget 1 -> the most important missing
     action, and say in the reply which need stays unserved.
   - **Shot roles**: `predator_burst` `prey_escape` `relationship_wide` `reaction` `obstacle` `reacquisition`
     `aftermath` `environmental_speed` `breakaway` (prey tears free and bolts); contact (user 2026-12-14):
     `pounce_contact` (predator lands on prey) `takedown_attempt` (trip, drag, clamp; prey still fighting at the end)
     `struggle` (prey bucks, kicks, thrashes against the grip) `fight_clash` (two rivals rear, swipe, grapple)
     `kill_steal` (a mob drives a predator off a kill) `ambush_strike` (croc / leopard bursts out and grabs); outside
     chases `action` `establishing`. A style 1 hunt / fight group with a slot <= 5 s takes a contact role there;
     3+ clips = build-up -> contact -> struggle / breakaway or aftermath. Each prompt adds a role,
     angle or information the others lack; never 10 prompts that differ by one adjective.
3. **Claude writes every prompt by hand, never Gemini, never a bank generator** (the
   story 1 holds up to 42 Muse slots; each prompt is written for its slot, which reads better than a combined
   bank). Check each against step 2: truth (no outcome the story lacks), event and coverage (`others there`), a
   different role / framing / angle per clip, vector = where the animal travels (still = `static`, no direction on
   rises / reaches), place + light the same as the scene (dusk: the animal still clearly lit), biology,
   relationship_wide max one. Eating = grazing only ("feeds / chews at the grass"); feeding on prey trips `gore`.
   Format of `.work/doc_edit/<key>/prompts.txt` (overwrite): `## G<n>` (or `## +<species>` extra group),
   then per clip a line `<role> <vector> | <camera> | <place> | <light>` and its beats as `- ` lines (untimed; the
   script times them to `dur_s`). **Beats per clip by `dur_s`**: under 5 s exactly one clean readable beat; 5–7.5 s
   one main beat + at most one secondary reaction; 8 s and longer up to four (timed by the script across the clip).
   Contact clips (`CONTACT_ROLES`): `dur_s` <= 6 s (QC error; a longer slot = a build-up / chase role), 1-2 beats.
   The script writes the header "Real-time footage at true natural speed (1x playback, 24 fps, ...). Wildlife
   documentary, ultra-photorealistic 4K, <dur_s>-second single continuous shot, 16:9, shot on <camera>, <place>,
   <light>. Natural true-to-life colors like ungraded camera footage: ..." and the shared closing sentence (ends
   "no slow motion, no speed ramp, no high-frame-rate look"):

       ## G4
       pounce_contact L>R | elevated rear three-quarter wide from far and high, fast tracking vehicle | open short-grass savanna, Maasai Mara, dry season | bright harsh African midday sun high overhead, short hard-edged shadows, sun-bleached straw-gold grass
       - Exactly one adult lioness bolts left to right after exactly one adult blue wildebeest, then slams her forepaws onto its rump in a burst of dust; the wildebeest bucks hard and staggers on.
       ## G7
       fight_clash static | medium-wide, low side angle, 400mm telephoto, handheld | dusty open patch of savanna | bright harsh African midday sun high overhead
       - Two adult male lions rear chest to chest, trade three fast heavy swipes and crash back down in one quick burst, then lunge and grapple at each other's manes.

   - Beats tell one continuous take in time order (start -> escalation -> end state); the vector, individual(s),
     place and light never change inside a clip. `place` matches the plan's ground look (`# LOOK` / `look=` in the
     spec, africa_1: dry-season floodplain, golden grass + floodwater) so the clip cuts in with its neighbours.
   - **One species per clip** (two of the same species ok); start "A single <species>" (or "Two <species>" /
     the exact count of the bible). Outside contact roles a predator and its prey are separate clips, intercut in the
     edit; `relationship_wide` (both in one distant frame) only when the geography cannot be told otherwise; max one
     per group, say it in the reply (two species morph more). Contact roles (morph safety): at most 2 animals
     touching (a third may run alongside, clearly separate), exact counts + each animal's markings ("exactly one
     lioness and one wildebeest"), medium-wide or wide with the full bodies in frame,
     a physical effect at the contact (dust burst, water spray). Ambush: "the crocodile explodes from the water and
     clamps onto the zebra's muzzle in a burst of spray; the zebra jerks back and scrambles in the mud". Kill steal:
     "six hyenas rush in whooping, one snaps at the lioness's flank, she whirls and swats, then gives ground in
     quick bounds".
   - **Vector** = one screen direction for the whole take: `L>R` `R>L` `away_UR` `away_UL` `toward` (only when it
     makes sense) `static`; write it out in the text ("left to right"...). Keep one axis across a chase sequence
     (the screenplay's travel direction: west-to-east = L>R). Never reverse, U-turn, mirror, flip, teleport, orbit.
     `static` = the animal moves in place (head turns, scanning, tail flicks, grooming), never a pose.
   - **Shot size (user 2026-12-14): medium-wide (trung-xa) or wide (xa) only**, Seedance too; never medium, medium
     close-up, close-up, detail (gates: the camera field must name `medium-wide` / `medium-long` / `wide` /
     `extreme wide` / `establishing`; `size` on close-up / medium shot / macro / tight framing words).
   - **Camera grammar** (input/SKILL.md, 2026-11-05): one shot, one primary camera move, no cuts or dissolves
     inside it; change at least one of vantage / shot size / movement from the previous prompt of the group, prefer
     two. Rotate: establishing wide with the animal in its setting · distant 300–600 mm telephoto wide behind grass
     (compressed depth) · prey-height simulated POV, medium-wide (camera at eye level, never body-mounted) · side-on
     200–400 mm speed-matched medium-wide tracking · elevated oblique aerial / top-down wide for route and formation ·
     high far diagonal-down wide · low ground-level medium-wide profile with grass parallax · wide static the animal
     crosses and exits · a motivated whip-pan reacquisition. **Never** (user 2026-12-14, permanent, gate `camera`):
     the POV from diagonally behind a running animal past its body toward the prey (over-shoulder / behind-the-hip).
     Name the shot size in the camera field: it fills the `shot_size` field. No drone flying through branches.
   - **Chase camera DNA** (adjust to the story): ~40% elevated extreme-wide / high-oblique distant, ~25% high-angle
     telephoto with pan or controlled zoom, ~20% horizontal medium-long side tracking, ~15% elevated rear
     three-quarter wide from far and high, the animals small in frame, never a POV past an animal's body. Far enough
     to see the whole body and the running line; roots/branches as parallax. Speed shots never slow motion.
   - **Outside chases** (edit-grammar "Visual thinking"): low tracking = hero's power, top-down over the canopy =
     scale, high = trapped/vulnerable, a static medium-wide of the crouched body before a lunge (the animal still
     breathing, ears moving), slow push-in (ending medium-wide) for a threat; dark animals in dappled light emerging from shade.
   - **Light**: the screenplay's phase (neutral ~5600K daylight by default; africa savanna / desert with no time in
     the screenplay (user 2026-12-14): "bright harsh African midday sun high overhead, short hard-edged shadows,
     pale-blue sky, sun-bleached straw-gold grass, pale dusty earth, heat shimmer over the ground, bright and airy
     exposure, not blown out"; dawn / dusk / night only when the scene says so, the animal still clearly lit; true
     golden hour = "soft warm low sun, natural colors"); no cyan cast, no heavy orange grade, no dark vignette.
   - **Biome lock** (plan.json `region`): amazon = tropical rainforest = broadleaf canopy, buttress roots, lianas, wet
     leaves, mud, streams; never snow, alpine, conifers/pine, autumn, desert, dry dust clouds (wet leaves, mud,
     droplets, bent ferns instead). africa = East/Southern African savanna: sun-bleached straw-gold grass, acacia / umbrella
     thorn trees, termite mounds, red dust, waterholes, kopjes; never snow, alpine, conifers/pine, autumn, rainforest.
     A wetland screenplay (Okavango, africa_1) = its floodplain: shallow floodwater, sedge, reeds, papyrus, dry
     islands with fan palms; the screenplay's place beats the generic savanna words.
     Region by species: Amazon (jaguar, ocelot, peccary, tapir, capybara, agouti, spider monkey, harpy eagle,
     tayra), African rainforest (leopard, duiker, okapi, forest buffalo, red river hog), Borneo/Asia (clouded
     leopard, sun bear, bearded pig, reticulated python).
   - **Biology**: mammals run, snakes slither, fish swim, birds fly, frogs hop, primates leap/scramble/climb,
     sloths move slowly (a "sloth runs" line -> urgent slow climb, and flag it), crocodilians short land bursts;
     solitary species stay solitary, herds/troops only with the bible's count.
   - Opening groups (slots before 1:30, edit-grammar "Opening"): one continuous event, so every prompt of it keeps the
     same individual(s), count, axis, light and site; medium / wide framings that show both sides come first.
   - **Story truth** (group line `truth sex=female age=young out=...`, user 2026-10-23): every prompt names it
     ("A single adult lioness", "a newborn wildebeest calf"). `out=kill` = the approach, the contact and the struggle;
     cut before the death, never the dead animal or feeding. A near miss stays a miss: the prey escapes in frame. `refused in library: sex 8, kill 2` = the library had that animal but not as
     the story needs: write exactly what was missing (the sex, the hidden pose, the miss).
   - Environment groups (`## G` with sp=none) describe the place only, no animal, with motion in it (wind in the
     grass, drifting mist, birds crossing).
4. `missing.py <video> --check`: QC gates (role/vector valid and stated, no contradicting direction, no direction on
   a still action, no reversal/orbit, biome words, biology, species named, gore / stare / pose / slowmo / camera /
   color words, shot size, beats per `dur_s`, pace on every beat, contact clip length, near-duplicates, budget) + a
   preview of roles per group; the Seedance fields of seedance.txt the same gates (no vector) + no seconds / music /
   narration / slow motion. Fix every error in prompts.txt / seedance.txt, re-run.
5. `missing.py <key> --write` (re-runs the gates, refuses on errors) -> `<video>/missing-prompt.txt`: THIẾU blocks,
   then extras; the Seedance blocks (`c3v6_seedance1`...) are their own file `seedance-prompt.txt`, always written beside it (empty when no slot; `seedance.py gen` reads it, paused: only on the
   user's word); `shot_id` `c3v6_9` = block 9 of Chann_3's video _6 (= the clip's file name, user 2026-11-10; files
   before keep `G2-S014`); a re-write that would move an already generated ID to another slot stops. stdout gives the save folder per group (= species name for tag-source): put them in the
   reply, never in the file. Videos planned before 2026-11-05 keep their `missing_prompts.txt`.

Reply: path, prompt count, per character roles (e.g. "báo: 1 pounce_contact, 2 predator_burst, 1 reaction"), skipped coverage and
why (footage already OK, budget), relationship_wide clips, biology flags. The user saves every generated clip of the
film into its own `<video>\shots` (user 2026-11-13), named by its shot_id: after-gen-vid checks that folder and puts
each clip on its slot, never tagged or filed (the `missing.py --write` line may still name the region `_check`: say
`<video>\shots` in the reply). The region `_check` (`D:\AI_video\_check`, `_africa\_check`, `_frozen\_check`) is the
shared library folder, filed by `/doc-edit ingest` (logo / delogo, tag, `organize.py [--africa|--frozen]`), never by
after-gen-vid. f1 / f2 films: no prompts (`missing.py` refuses).
Prompt QC cannot catch AI visual errors: the generated clips still need a look (tag-source issues, organize); contact
clips morph more (merged bodies, extra limbs). A generator refusing a contact clip: rephrase as "grip / clamp /
pounce onto" without the body part, never add blood.
