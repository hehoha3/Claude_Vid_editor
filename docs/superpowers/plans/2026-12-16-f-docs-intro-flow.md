# f_ docs intro + one-pass flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** f_ films get a docs intro (80-100 s), a plan that fills every slot, V1 with 2 edge fades + Cross Dissolves;
fa_ unchanged.
**Architecture:** one per-type `vtypes.INTRO` table read by the existing owners (plan / story / intro / place /
build_four_files); no new pipeline.
**Tech Stack:** Python 3.12, `--selftest` asserts + `dvr_cowork/tests` unittest, Resolve 21.1 API (`AddTransition`).
**Spec:** docs/superpowers/specs/2026-12-16-f-docs-intro-flow-design.md

## Global Constraints
- fa_ numbers stay: intro 30-75 s, aim 50, Story 1 >= 90 %, intro shots (0.8, 1.2, 6.0, 10.0), trailer passes.
- f_ intro: 80-100 s, aim 90, story-1 share 0, intro shots (2.0, 3.0, 8.0, 12.0), style docs.
- Legacy / unknown names behave as fa_ (footage_ai).
- Refactor owners; no second code path; Edit tool for .py (no heredocs).

## Review Focus
1. A legacy name (no prefix) must keep every fa_ value (INTRO row footage_ai).
2. plan.py run twice (`--sub-broad` flag plus footage auto) must not double-apply anything.
3. `black_fades()` re-run (render, hide_logo) must not stack dissolves.
4. A cut with no source handles: dissolve falls back, never fails the step.
5. fa_ black slot / impact path untouched when the film is fa_.

### Task 1: vtypes INTRO table
Files: dvr_cowork/vtypes.py, dvr_cowork/profile.py (`stories --type`), dvr_cowork/tests/test_profiles.py
- [ ] RED (selftest): `intro_of("f_en_africa_151226_1")["range"] == (80, 100)`, `intro_of(None) is INTRO["footage_ai"]`;
  `intro_ok(90, "footage") and not intro_ok(76, "footage_ai") and not intro_ok(79, "footage")`;
  `intro_mix([2, 3], "footage")["ok"]`; `shot_lim("f_en_africa_151226_1", True) == (2.0, 3.0, 8.0, 12.0)`;
  `stories(30, exact=True, vtype="footage")["intro_s"] == 90`.
- [ ] GREEN: `INTRO = {type: {"range", "aim", "story1", "style", "shot"}}`; `intro_of(x)` accepts a type id, a
  video name / path or None; drop INTRO_MIN_S / INTRO_MAX_S / INTRO_AIM / INTRO_STORY1 (callers move to intro_of).
- [ ] profile `stories --type f|fa`; unittest green.

### Task 2: plan.py
Files: .claude/skills/doc-edit/scripts/plan.py
- [ ] RED: selftests: `fill_mode(True)` sets SUB_BROAD, LATE_SUB, LATE_SUB_T 0 (restored after); `intro_beats(...,
  style="docs")` leaves slots untouched; kin: ostrich slot refuses a bird-song file, jackal slot refuses a wild-dog
  file, a meerkat file matches a meerkat slot `call`.
- [ ] GREEN: `fill_mode(on)` owns the three flags (import and main); main: footage (ai_max 0) -> fill_mode(True);
  docs intro -> no snap / split / outro, no highlights; intro_ok message by type; ANIMALS + KIN.

### Task 3: story.py intro bounds
- [ ] RED: f_ beats with an intro: intro shots inside (3, 8) on average; fa_ unchanged.
- [ ] GREEN: intro lim = `intro_of(vtype)["shot"]`.

### Task 4: intro.py docs style
- [ ] RED: `STYLE["docs"]` dirs == ("music/BiAn_KhamPha",), no impact; `rank()` for docs puts a quiet-rise track before
  a drum track; trailer order unchanged.
- [ ] GREEN: STYLE table, `rank(prof, T, imp, style)` extracted from main, candidates(dirs).

### Task 5: place.py V1 joins
- [ ] RED: `joins(starts_ends, f_)` (pure): f_ -> edge fades only + dissolve cuts at touching items; fa_ -> 4 fades.
- [ ] GREEN: `black_fades()` uses it; dissolves via `AddTransition` (center -> left -> right), skip existing.
- [ ] Resolve check on a copy of a timeline (read back transition count), restore.

### Task 6: build_four_files
- [ ] RED: f_ film intro 90 s passes, 76 s fails "outside 80-100"; f_ 0.x shot bounds (2, 8, 12); fa_ unchanged.
- [ ] GREEN: `intro_check(scenes, vtype)`, shot_bounds by INTRO row.

### Task 7: docs + memory
storycraft.md, create-doc-mov SKILL.md, formats.md, timing-and-voice.md, doc-edit SKILL.md / new-video.md /
intro.md / edit-grammar Opening, audio-expert online_sources.md (Suno Sounds), CLAUDE.md, memory.

### Task 8: real-film check + final review
plan.py on a real africa spec as f_ (`--out`, scratch): THIẾU 0, intro shots 3-8 s, A6 counts; full suite; fresh
reviewer on the diff.
