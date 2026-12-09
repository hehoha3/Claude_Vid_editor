---
model: sonnet
name: hide-logo
description: Remove broadcast / AI-generator logos (BBC, Veo, Gemini, channel watermarks...) from shots - MiniMax-Remover inpainted copies into D:\AI_video\_nologo, relinked in Resolve; find logos in a folder; overwrite originals when a video is done. Use for /hide-logo, "shot ở 21:38 có logo góc trên trái", "remove the logo on shot_NNN", Object Removal of a logo.
---

# Hide logo

`S = .venv/Scripts/python.exe .claude/skills/hide-logo/scripts/hide_logo.py`. Run each command once; reply in
Vietnamese only from its stdout, one line per clip (clip, `RESIDUE`, `FAILED`). Never open images (exception
below); the user checks in Resolve. Day project: prefix Resolve commands with `DVR_TIMELINE=channN_vidK`.

Engine: MiniMax-Remover in `D:\tools\minimax_remover` (~30 s per short clip, one clip at a time, fills only the
glyphs). "not installed" -> stop and tell the user; no other fill. Copies -> `D:\AI_video\_nologo\` (Z: sources ->
`_nologo\z\`, used by plan.py), recorded in `.work/hide_logo/nologo.json`; `NOLOGO_DIR` overrides (africa:
`D:\AI_video\_africa\_nologo`). Originals stay untouched until Done; a rerun always reads the original.

## Commands
| Case | Command |
|---|---|
| Logo at timeline times (usual) | `S --at 21:38 tl 05:12 tr 07:40` (corner optional after each time) |
| One shot | `S "<shot_NNN \| path>" [tl\|tr\|bl\|br] [--end] [--box x0,y0,x1,y1 ...]` (a path works without Resolve) |
| Folder scan | `S "<folder>"` -> markers on V1 (Purple logo, Yellow suspect) + `.work/hide_logo/check_list.txt` |
| After the scan review | `S --execute` (markers -> fill + relink) or `S --list [file]` (`/doc-edit delogo`, no relink) |
| Which V1 shots have the logo | `S --timeline [name]` (read only) |

Detection: known templates `logos/*.npy` (BBC, box widened over "EARTH"), else static corner edges, else a logo
only at the start / popping in late (`--end` forces it). No argument -> ask for a folder or a shot.

**`--box`** (640x360 px, tight around the glyphs, one box per logo, every line of a multi-line logo inside):
Gemini star `566,286,594,314`; BBC missed `0,3,50,21`; BBC / PLANET / EARTH `2,10,60,50`; old smeared delogo
`MM_MASK=box ... --box 0,3,74,22` (last resort).

**"no logo found" or the user says it is still there:** one ffmpeg crop of the ORIGINAL's corner (frames at ~10 /
50 / 90 %, `crop=iw/3:ih/4`, `drawgrid`) -> read the glyphs' extent -> `--box` with 2-5 px margin -> one crop of the
`_nologo` copy (first / middle / last frame, 2-3x zoom) to confirm clean. These are the only images to open.

New recurring logo the user confirms: save `grad(sample(p)[0])[y0-2:y1+3, x0-2:x1+3]` of one clean example as
`logos/<name>.npy`, then check a few logo-free clips for false hits.

## Overwrite at Done
After `/doc-edit done`: `S --pending`; copies listed -> ask "Bạn có muốn ghi đè các file trong folder _nologo lên
các file gốc của chúng không?" with the list. Only on "có": `S --overwrite-all` (closes + reopens the project,
relinks, re-sets black fades; Z: never overwritten). Resolve was quit (file locked) -> user reopens the project,
then `S --relink`. Reply: overwritten, relinked, kept (Z:), problems. Undo one clip: Replace Clip to the original.

Knobs (env): `MM_STEPS` (2), `MM_CROP` (336x192).
