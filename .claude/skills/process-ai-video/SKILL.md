---
model: sonnet
name: process-ai-video
description: Make AI clips in D:\AI_video look like real camera footage (blacks, saturation, casts, detail, 1920x1080, grain) and cut character-sheet head frames, overwriting in place or filing into a library root (--location). Use for /process-ai-video, "AI clip trông giả / less fake", or removing character sheets.
---

# Process AI video

Pass the user's source and `--location` through as given (quoted); never derive a location from the source.

    .venv/Scripts/python .claude/skills/process-ai-video/scripts/process_ai_video.py                # all new clips, in place
    .venv/Scripts/python .claude/skills/process-ai-video/scripts/process_ai_video.py "D:\AI_video\_africa\_check"   # folder / files, in place
    .venv/Scripts/python .claude/skills/process-ai-video/scripts/process_ai_video.py "D:\AI_video\_africa\_check" --location "D:\AI_video\_africa"

- **No `--location`** (user's choice: no copies kept): each original is replaced in place, same name + extension,
  only after its render is checked. Z: sources are refused (read + copy only).
- **`--location DIR`** (an output root, not a file name; needs a source): the selected files only, rendered into
  DIR, checked, then filed by `organize.file_into` (tag-source `organize.py` naming: `<species>/<species>_<caption
  keywords>-<size>.<ext>` or `landscape/`, `-2` on a clash, never overwrites). Not tagged, a gate fails (sure=false,
  issues, no folder) or a character sheet was cut (tags no longer trusted) -> `DIR\_check` = `needs tagging`. Clips
  graded before are only filed. The source goes only after the final file is written (Z: sources: only read).
  An output root inside the scanned folder is never rescanned.

~750 clips take ~1 h: `run_in_background`. Tags of a clip still described by them (no sheet cut) follow it to its
new content hash + path in the scan-source index (+ YOLO cache, ledgers); others show as removed + new after
`scan-source` (`scan_source.py ai`) and need tag-source (say so).

**Never twice:** processed clips carry the metadata marker `comment=ai_look_v3cs` and are skipped.
`.work/process_ai_video/done_index.json` (final path -> size + mtime) skips unchanged clips without an ffprobe; new,
moved or replaced files are checked by marker. Logo state is separate (hide-logo `done.json`). `ai_look_v3` (graded before the sheet cut) -> only step 0, re-encoded only if a
sheet is found. `ai_look_v2` -> only the v3 colour stage (step 6) + step 0, no second base grade / softening / grain.

## Per clip (measured, not fixed values)
Targets from the user's real stock footage (`Z:\Unseen\Amazona\video`): luma p1 ~0.08, p99 ~0.85.
0. Character-sheet cut (replaces the old Resolve skill trim-character-sheet; clips enter Resolve clean): first 24
   frames decoded in memory (gray 480x270, native fps). Sheet = biggest frame-to-frame jump in the first 8 frames > 35
   and >= 3x the clip's median jump; fallback: leading frames showing a panel grid. Those frames are cut (`trim`),
   audio trimmed by the same time and re-encoded AAC 192k (else audio copied). Expected frames = original - cut; 1
   frame is normal. Thresholds `CS_*`, `CUT_*`, `EDGE`; a sheet > 8 frames, or with neither cut nor grid, is missed.
1. White balance from near-grey midtones: teal/blue AI "cinematic" casts removed hard, warm casts (sun, golden hour)
   touched lightly.
2. Levels: crushed blacks lifted to ~0.075; highlights raised toward 0.86, max +20 % (dark scenes stay dark).
3. Saturation: mild global trim + -8 % on reds/yellows and cyans/blues (AI pushes these to the limit).
4. Micro-detail softened (negative unsharp): no crunchy, plastic edges on fur and leaves.
5. Lanczos fill to 1920x1080 (AI clips are 1216x672 / 1280x720), then fine temporal luma grain.
6. Colour v3 (user found v2 too vivid): measured after steps 1-3, saturation only pulled down, ~20 % under the stock
   footage. Global s90 (lit pixels) -> 0.55; per hue band (r y g c b m) p75 above target -> huesaturation pull, max
   -35 %. ffmpeg `eq` desaturates less than its factor: measured once, factor corrected (`s90_out` in the log).
   Targets `S90`, `HUE_T`.
Render -> temp file (next to the original, or in DIR) -> frame count and audio streams must match -> replaces the
original / is filed. Audio copied. A failed render or check keeps the source; the run goes on.

## Reply (Vietnamese)
Counts (done / skipped / needs tagging / failed), FAILED lines, CHARACTER SHEET CUT list (clip + frames cut), STRONG
WB SHIFT list (big colour correction: ask the user to look at a few); `--location`: one `source -> final | status`
line per clip. Per-clip values: `.work/process_ai_video/log.jsonl`.

## Test before changing parameters
`--compare <outdir> <files>` renders original | graded side by side without touching originals (refused with
`--location`); out dir outside D:\AI_video, delete it after review. `--selftest`: temp clips only.
