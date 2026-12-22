# Timing and narrator planning

## First calculate a film budget

Runtime T is not a quota: the asked N is nominal (`dvr_cowork duration parse`), T comes out of the story. With words per minute R (the measured voice; build picks it), voice word count W, nonvoice holds H and transitions X: V = 60W/R and T ≈ V + H + X; aim T at `profile stories` `aim_min` (1h: 66:00; the planned T must be >= 63:00), else change the story (a beat more / less), never filler. At 60:00 with R = 125:

| W | Approximate spoken duration | Picture/sound time left |
| --- | ---: | ---: |
| 3,000 | 24:00 | 36:00 |
| 4,500 | 36:00 | 24:00 |
| 6,000 | 48:00 | 12:00 |

These are estimates; punctuation and TTS speed change them. If the user wants restrained voice at roughly 50 words per finished minute, specify the ~35–36 minutes of natural-sound/picture-led scenes and enough distinct footage for them. Prefer 65–80% voiced runtime when there is no stronger user direction (user 2026-12-20: a little denser than before, still natural: breaths and sound-only holds stay). Do not equate chapter end time with voice duration.

## Generate onsets

- Default first spoken onset = 0.6 s.
- For each voice block, assign start, approximate spoken duration and intended after-block hold. The next onset must be after the previous block ends.
- Use shorter intervals over a map, chase or urgent discovery when useful; use 5–12 second rests after reveal, failed strike or reversal; occasionally longer verified observational passages when the visual genuinely advances the story. Rests between ordinary blocks stay short (config `[pacing]` caps them: body ~6 s, intro ~4 s).
- Density must be variable. Never set identical gaps across a long film without examining the emotional beat.
- Avoid one timestamp holding an unmanageably long paragraph. Aim roughly 15–45 words per voice block, sometimes shorter for a key question. If the engine produces unexpectedly long audio, split the block and add a matching timestamp and VI line.
- Do not make precise delivery promises from word count alone.
- Set the visual end of each story independently from the last voice onset. The narrator may finish earlier, with meaningful environment/sound action carrying the remainder.

## Measure generated voice when possible

For the user's recorded voice, each nonblank transcript line maps in order to 1.mp3, 2.mp3, … N.mp3. Probe each duration, then lay it from the corresponding onset to onset + actual length. Revise the next onset if there is unintended overlap, or edit the voice block/hold if a boundary spills into the next story. Align to picture lock in DaVinci. The optional validator manifest is a JSON array of durations in transcript order, in seconds:

    [5.42, 7.61, 4.88]

Alternatively accept an object keyed by 1-based line numbers:

    {"1": 5.42, "2": 7.61, "3": 4.88}

The validator confirms one duration for every block and flags any overlap or final overflow. It cannot judge whether a hold is emotionally effective or the footage really exists.

## Chapter example

For a 60-minute film, an editorial option is 00:00–01:10 intro (style 1 30–75 s, style 2 80–100 s; its own beats decide), 01:10–07:30 fast Story 1, 07:30–21:00 Story 2, 21:00–35:00 Story 3, 35:00–52:00 Story 4, 52:00–60:00 finale (style 1). Style 2, 30 min: 00:00–01:30 intro, 01:30–08:30 chapter 1 (process, 7 min), 08:30–18:30 chapter 2 (place, 10 min, the most footage), 18:30–23:30 chapter 3 (relationship), 23:30–29:30 chapter 4 (animal), 29:30–32:30 chapter 5 (issue) + ending: each length is its content (docs-craft.md "Chapter length"). These are design examples, never a fixed requirement. The first two stories may be faster when requested; later stories should develop different stakes, not replay the same chase with different animals.
