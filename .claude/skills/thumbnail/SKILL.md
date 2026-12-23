---
model: sonnet
name: thumbnail
description: Finish a YouTube wildlife thumbnail from an image the user gives - 16:9 crop, bright vivid grade, headline + red line + channel logo - with headless PhotoCraft into <video>\thumb\ (image in a video folder) or D:\Thumbs\<stem>\ (layered PSD, clean PNG + final JPG at the source crop's resolution). Use for /thumbnail, "làm thumbnail", "chỉnh ảnh thumbnail", "thêm chữ/logo vào thumbnail".
---

# Thumbnail finish

`/thumbnail <image> <region> <logo> "<headline>"` (any order: the region is the word `amazon` / `africa` /
`frozen` (old `himalaya`) / `ocean`, the logo `avaN` or a path, the headline the quoted text): all four required; ask for a missing
one (no default logo; user 2026-11-07). Region (user 2026-11-08): when not typed, take it from the video folder name
the image sits in (`D:\Chann_N_*\fa_africa_121126_2\` -> `africa`; old names `africa_061126_2`, `himalaya_` = frozen); an image
outside a video folder, or a folder name with no region prefix -> ask. Pass `--region <region>`.
- Region look: `africa` / `frozen` = their rules below (two runs); `amazon` / `ocean` = the default look (one run).
- Logo shorthand (user 2026-10-16): `avaN` (ava1, ava2, ...) = `D:\Thumbs\_channel_medias\avaN_gif.gif`, one per
  channel; file missing -> say so, ask. Every `avaN` run gets `--prefix channN_` (-> `chann1_thumb_7.psd` ...).
- `ava1+ava2[+avaN...]` (user 2026-10-20) = one run per logo, same image / headline / flags; runs after the first use
  the moved source (`D:\Thumbs\<stem>\<stem>.<ext>`, or `<video>\thumb\<stem>.<ext>`).
- Headline: always UPPERCASE (user 2026-10-16: pass `--text` upper-cased), otherwise exactly as typed, never
  "corrected"; a likely typo -> mention it, don't fix.
- Layout A = default. **Layout B** (user 2026-12-21, `assets/layout-B-guide.png`) only when the user says `B` /
  "layout B" -> add `--layout B`; the headline = the SHORT MAIN TITLE. Centred gold title (Oswald Bold) under two fixed
  lines "Territorios Salvajes" / "VIDA SALVAJE DE ÁFRICA", set high, BEHIND the main subject only (largest
  YOLO-World animal box -> SAM 2.1 mask, `.models/`; TITLE group mask); channel logo top-right, `D:\Thumbs\4k.png`
  bottom-left; no red line, no outline. Same grade / region runs.

## Fast path: 1 command, 1 image look, ~25 s (B ~30 s: the subject mask runs beside PhotoCraft)
1. Run directly (no preflight; the script checks files and stops with a clear error):

       .venv/Scripts/python.exe .claude/skills/thumbnail/scripts/thumb.py finish "<image>" --region <region> --text "<headline>" --logo "<logo>"

   No other flags (Africa / Frozen: the two runs below): the rest is the user's confirmed taste: centred 16:9 crop at the source resolution (user 2026-12-22, was 3840x2160; layout px / pt are given at 3840 and scaled), layout A, WB
   neutralises the R/B cast, BRIGHTNESS + VIBRANCE auto-target `references/look-ref.png` (bright daylight, vivid:
   p50 0.34 / sat 0.50) with one measured correction, Montserrat Black white text auto-sized, thin outline, light
   shadow, red line under the text, logo top-left. Headline block sits LOW: red line bottom 108 px (at 3840) above the
   frame edge = the left margin (`--bottom N` moves it; larger = higher).
   **Africa** (user 2026-11-03; region `africa`, `--region africa` on both runs) -> TWO runs per logo (the bare AFRICA defaults are too
   yellow, midtone cast -B 0.19), same image / headline / logo / prefix; exposure stays auto:
   - base (`<stem>`): `--vibrance 40 --warm 0 --yellow-sat 0 --wb 0,0,10` (soft olive-gold grass, cast ~-B 0.09);
   - `_v2`: same + `--curve 7 --yellow-sat 8` (slightly more contrast and yellow), on the moved source.
   The rest comes from `AFRICA` in thumb.py (greens +10, gamma 1.3, curve 3, BG_DARKEN 0). Reply with both files.
   **Frozen** (ex-Himalaya, user 2026-11-11; no colour changes) -> TWO runs per logo, same rest: base `--no-color --curve 0`
   (light only), `_v2` `--no-color` (light + default contrast, curve 6) on the moved source; only p50 is checked (sat stays the source's). Reply with both files.
2. JSON: `warnings` empty, `final_vs_target` close (within ~0.03 / 0.05).
3. Look at `<folder>\<final>` once. QC: who does what in 1 s; text / line / logo cover no face, mouth, claw or contact
   point; no halo or ugly cast; anatomy believable.
4. Reply in 3-4 lines: folder + file names, final_vs_target, one QC line. No stats dump, no extra images.

Step 2/3 fails -> ONE correction run (writes `_v2`, never overwrites), changing only the failing thing:
- A: text / line covers the action -> `--bottom N` (higher) or `--crop`;
- B: the mask hides letters behind the wrong animal -> `--title-front`;
- centred crop cuts eyes / mouth / claws / coil -> `--crop x,y,w,h` (source px, 16:9);
- `headline overflows` -> `--size <smaller pt>`; `\n` in `--text` = line break;
- user wants another look: `--exposure EV`, `--vibrance N`, `--wb c,m,y`, `--yellow-sat`, `--stroke 0`, `--line none`,
  `--vignette` (see `thumb.py finish -h`).
Still wrong -> stop, say what is off; the user fixes it in the PSD.

## Output: `<video>\thumb\` or `D:\Thumbs\<stem>\` (`--out-dir` changes the root)
- **Image inside a video folder** `D:\Chann_N_*\<video>\` (user 2026-11-07): everything goes into `<video>\thumb\`
  (created by the script; source moved in; runs after the first use `<video>\thumb\<name>`). The user renames the final they approve to
  `done.jpg`; never rename to / write `done.*` yourself.
- the source, MOVED in by the script (`D:\Thumbs\thumb_1.png` -> `D:\Thumbs\thumb_1\thumb_1.png`; user 2026-10-16, a
  copy until then); a different image under that name there -> the script stops;
- `<stem>.psd`: named layers (WB_NEUTRAL, BRIGHTNESS, CURVE_GLOBAL, HSL_YELLOW_GREEN, VIBRANCE, SUBJECT_POP,
  BG_DARKEN/BG_DESAT neutral, VIGNETTE, SAFE_GUIDE hidden, LOGO, HEADLINE, RED_LINE; B: BADGE, TITLE group =
  SERIES + BRAND + HEADLINE with the subject mask) for hand tweaks in PhotoCraft;
- `<stem>_clean.png` (crop resolution) without logo / badge / text / line;
- `<stem>_final.jpg` (crop resolution) for YouTube. JPG on purpose (user 2026-10-15): quality
  90 -> 70 until under YouTube's 2 MB limit (`final_quality`, `final_mb` in the JSON). Never PNG unless asked;
- name taken -> `<stem>_v2`, `_v3`...

## Rules
- Never edit, overwrite or delete the source (moving it into its folder is the only exception); outputs are never
  overwritten.
- `D:\Thumbs\_done` and `_channel_medias` are the user's: read a file there only when the user names it (`avaN` names
  the logo).
- Grade / crop / text only: never add, remove or redraw animals. Broken anatomy -> tell the user, stop.
- photocraft-cli error -> report the printed error, stop; never rerun the same command unchanged.
- `references/visual-dna.md` (composition / anatomy notes) only when the user asks why a thumbnail is weak.
- Ideas / generation (Google Flow, ArtCraft): not built yet.
