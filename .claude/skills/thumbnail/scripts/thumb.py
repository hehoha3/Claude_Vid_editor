"""Thumbnail finish via headless PhotoCraft (photocraft-cli). Never edits the source image (only moves it into its
folder), never overwrites.

  thumb.py stats IMAGE
  thumb.py finish IMAGE --text "LINE 1\\nLINE 2" --logo LOGO.png --layout A|B [grade/crop/text overrides]
  thumb.py --selftest

finish -> <out-dir>/<stem>/, or <video>/thumb/ for an image in a video folder D:\\Chann_N_*\\<video> (source moved in) with <stem>[_vN].psd (layered), <stem>_clean.png
(no text/logo), <stem>_final.jpg (< 2 MB when it fits), all at the 16:9 crop's own resolution (no resampling). Brightness/saturation auto-target the look of references/look-ref.png.
"""
import argparse, filecmp, json, math, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from dvr_cowork.stills import still_stats  # noqa: E402

PC = r"C:\Program Files\PhotoCraft\photocraft-cli.exe"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
REF_W = 3840  # LAYOUT / --size / --stroke / --bottom are authored at this width, scaled to the crop (user 2026-12-22)
W, H = REF_W, 2160  # this run's canvas = the 16:9 crop, set in cmd_finish
# Safe boxes (x0, y0, x1, y1) at 3840x2160, read from assets/layout-*-guide.png. A logo / badge is pinned to the
# box corner nearest the frame corner. em = glyph width per char (measured), max_pt caps the auto size.
LAYOUT = {
    "A": {"logo": (96, 66, 960, 420), "title": (96, 1512, 2349, 2070), "anchor": "bottom", "align": "left",
          "font": ("Montserrat", "Black"), "em": 0.82, "max_pt": 300, "stroke": 3, "line": "#ff0000"},
    # B (user 2026-12-21, input/layout-B.png): channel logo top-right, 4K badge bottom-left, two fixed lines over the
    # short main title, all centred, set high and BEHIND the main subject only (subject_mask); gold title.
    "B": {"logo": (3330, 40, 3800, 300), "badge": (40, 1880, 340, 2120), "title": (300, 400, 3540, 800),
          "anchor": "top", "align": "center", "font": ("Oswald", "Bold"), "em": 0.446, "max_pt": 340, "stroke": 0,
          "line": "none", "gradient": ("#F7E6CB", "#B5865A"),
          # HEADLINE layer mask (user 2026-12-23, ref fa2_es_africa_161226_2\thumb.png): solid down to 35 % of the
          # glyph height, then fades to clear at the glyph bottom
          "fade": (0.35, 1.0),
          # (layer name, text, font, style, pt, tracking, colour, cap top y)
          "over": [("SERIES", "Territorios Salvajes", "Oswald", "Medium", 90, 40, "#E9CB9C", 130),
                   ("BRAND", "VIDA SALVAJE DE ÁFRICA", "Montserrat", "SemiBold", 76, 120, "#F1EADF", 255)]},
}
MODELS = ROOT / ".models"  # yolov8s-worldv2.pt (shared with doc-edit yolo.py), sam2.1_b.pt; ultralytics fetches missing ones
BADGE = r"D:\Thumbs\4k.png"
# Look target = still_stats of references/look-ref.png (user's reference, 2026-10-15): bright daylight, vivid colour.
TARGET = {"p50": 0.34, "sat": 0.50}
# *_africa_N images (user 2026-10-22): golden-hour savannah ADN of his reference frame (bright luminous lime-gold grass,
# lifted shadows, warm light, p50 .58 / sat .59 / midtone RGB .72 .53 .29), NOT the earlier muddy-olive v2/v3 looks.
AFRICA = {"warm": 20, "bg_ev": 0.0, "yellow_sat": 8, "green_sat": 10, "gamma": 1.3, "curve": 3}
AFRICA_TARGET = {"p50": 0.58, "sat": 0.59}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def auto_wb(st, keep_warm=False):
    """colorBalance midtones [cyan-red, magenta-green, yellow-blue] that pull R/B toward neutral; green is left
    alone (foliage, and look-ref itself is +G). thumb_1 (-B 0.076) -> [-5, 0, 8], what was hand-picked.
    keep_warm (africa): only fix a cool cast, never remove red/yellow."""
    rgb = st["midtone_rgb"] or [0.5, 0.5, 0.5]
    m = sum(rgb) / 3
    r, b = int(clamp(round(-(rgb[0] - m) * 80), -15, 15)), int(clamp(round(-(rgb[2] - m) * 105), -15, 15))
    return [max(r, 0), 0, min(b, 0)] if keep_warm else [r, 0, b]


def look_delta(st):
    """(EV, vibrance) that move an image with stats st toward TARGET; display luma ~ linear^(1/2.2)."""
    p50, sat = st["luma_p1_p10_p50_p90_p99"][2], st["sat_mean"]
    return 2.2 * math.log2(TARGET["p50"] / max(p50, 0.02)), (TARGET["sat"] / max(sat, 0.05) - 1) * 120


def pc(*args, timeout=300):
    r = subprocess.run([PC, *map(str, args)], capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if r.returncode != 0:
        sys.exit(f"photocraft-cli failed ({r.returncode}): {(r.stderr or r.stdout).strip()[-800:]}")
    return r.stdout


def info(path):
    return json.loads(pc("info", path, "--compact"))


def run(src, cmds, out, *extra):
    args = ["run", src]
    for cid, params in cmds:
        args += ["--cmd", cid] + (["--params", json.dumps(params, ensure_ascii=False)] if params is not None else [])
    lines = pc(*args, "--out", out, *extra).splitlines()
    return [json.loads(l) for l in lines if l.startswith("{")]


def edit_psd(psd, cmds):
    """Run cmds on this run's own PSD and replace it (via a temp file)."""
    tmp = psd.with_name(psd.stem + "_tmp.psd")
    res = run(psd, cmds, tmp)
    os.replace(tmp, psd)
    return res


def render_final(psd, final):
    """PSD -> JPG at the canvas size (user 2026-12-22: the source resolution; was 3840x2160), quality stepped down until under YouTube's 2 MB."""
    for q in (90, 85, 80, 75, 70):
        tmp = final.with_name(final.stem + "_tmp.jpg")
        run(psd, [], tmp, "--quality", str(q))
        if tmp.stat().st_size < 2_000_000 or q == 70:
            os.replace(tmp, final)
            return q


def crop_169(w, h):
    """Largest centred 16:9 rect inside w x h."""
    if w * 9 >= h * 16:
        cw, ch = h * 16 // 9, h
    else:
        cw, ch = w, w * 9 // 16
    return (w - cw) // 2, (h - ch) // 2, cw, ch


def free_stem(out_dir, stem):
    """stem, else stem_v2, stem_v3... - the first with none of the three outputs on disk."""
    def taken(s):
        return any((out_dir / f"{s}{suf}").exists() for suf in (".psd", "_clean.png", "_final.jpg"))
    if not taken(stem):
        return stem
    n = 2
    while taken(f"{stem}_v{n}"):
        n += 1
    return f"{stem}_v{n}"


def video_dir(p):
    r"""D:\Chann_1_x\<video>\a.png or ...\<video>\thumb\a.png -> D:\Chann_1_x\<video>; elsewhere -> None."""
    for d in Path(p).parents:
        if re.match(r"chann_\d+_", d.parent.name, re.I) or (
                d.parent.name == "_done" and re.match(r"chann_\d+_", d.parent.parent.name, re.I)):
            return d
    return None


def fit_size(lines, lay):
    """Rough pt size (72 ppi = px) so the longest line and all lines fit the title box (lay["em"] px per pt per char)."""
    x0, y0, x1, y1 = lay["title"]
    return int(min((y1 - y0) / (1.15 * len(lines)), (x1 - x0) / (lay["em"] * max(len(l) for l in lines)), lay["max_pt"]))


def scale_layout(lay, k):
    """LAYOUT (px / pt at REF_W) -> the same layout on a canvas k times as wide."""
    r = lambda v: round(v * k)
    return {**lay, **{key: tuple(map(r, lay[key])) for key in ("logo", "badge", "title") if key in lay},
            "max_pt": r(lay["max_pt"]), "stroke": r(lay["stroke"]),
            "over": [(n, t, f, st, r(pt), tr, c, r(y)) for n, t, f, st, pt, tr, c, y in lay.get("over", [])]}


def named(cid, params, name):
    return [(cid, params), ("layer.setProps", {"name": name})]


def place(path, box, name):
    """Embed path at 90 % of box, pinned to the box corner nearest the frame corner -> (cmds, scale %)."""
    g = info(path)
    x0, y0, x1, y1 = box
    s = min((x1 - x0) / g["width"], (y1 - y0) / g["height"]) * 0.9
    w, h = g["width"] * s, g["height"] * s
    cx = x1 - w / 2 if x0 > W / 2 else x0 + w / 2
    cy = y1 - h / 2 if y0 > H / 2 else y0 + h / 2
    return named("file.placeEmbedded", {"path": str(path), "scale": round(s * 100, 2), "center": [int(cx), int(cy)]},
                 name), round(s * 100, 2)


def subject_mask(src, crop, out):
    """Main subject = largest YOLO-World animal box, cut out by SAM 2.1 (PhotoCraft's headless select.subject /
    select.object grab sky + trees, 2026-12-21) -> white-on-black PNG of the crop. False = no animal."""
    from PIL import Image
    from ultralytics import SAM, YOLOWorld
    det = YOLOWorld(str(MODELS / "yolov8s-worldv2.pt"))
    det.set_classes(["animal", "bird", "fish", "reptile"])
    boxes = det.predict(str(src), conf=0.1, verbose=False)[0].boxes.xyxy.tolist()
    if not boxes:
        return False
    box = max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    m = SAM(str(MODELS / "sam2.1_b.pt")).predict(str(src), bboxes=[box], verbose=False)[0].masks.data[0]
    x, y, cw, ch = crop
    Image.fromarray(m.cpu().numpy().astype("uint8") * 255).crop((x, y, x + cw, y + ch)).save(out)
    return True


def cmd_stats(a):
    d = info(a.image)
    w, h = d["width"], d["height"]
    print(json.dumps({"image": a.image, "size": [w, h], "aspect": round(w / h, 3), "crop_169": crop_169(w, h),
                      "out_dir_ok": Path(a.out_dir).is_dir(), **still_stats(a.image)}, ensure_ascii=False))


def cmd_finish(a):
    src, logo, out_dir = Path(a.image).resolve(), Path(a.logo).resolve(), Path(a.out_dir).resolve()
    lay = LAYOUT[a.layout]
    if a.title_y:  # B: move the whole TITLE block (SERIES + BRAND + HEADLINE), + = down
        x0, y0, x1, y1 = lay["title"]
        lay = {**lay, "title": (x0, y0 + a.title_y, x1, y1 + a.title_y),
               "over": [(*o[:-1], o[-1] + a.title_y) for o in lay.get("over", [])]}
    if a.fade is not None:
        lay = {**lay, "fade": None if a.fade == "none" else tuple(map(float, a.fade.split(",")))}
    for p in (src, logo, Path(PC), *([Path(BADGE)] if "badge" in lay else [])):  # fail before the source is moved
        if not p.is_file():
            sys.exit(f"missing: {p}")
    if not out_dir.is_dir():
        sys.exit(f"out dir missing: {out_dir}")
    # One folder per thumbnail; the source is MOVED into it (user 2026-10-16, was a copy until then).
    # Source already in it -> reuse; a same-named file already there -> never overwrite, work on that one.
    # Image inside a video folder D:\Chann_N_*\<video>\ -> <video>\thumb\ (user 2026-11-07);
    # <video>\thumb\done.* = the final the user approved (they rename it).
    vdir = video_dir(src)
    if vdir and vdir.name.startswith("_"):  # _pushed / _done are the user's
        sys.exit(f"not a video folder: {vdir}")
    work = vdir / "thumb" if vdir else src.parent if src.parent.name == src.stem else out_dir / src.stem
    work.mkdir(exist_ok=True)
    if not (work / src.name).exists():
        shutil.move(src, work / src.name)
        if not (work / src.name).is_file():
            sys.exit(f"move failed: {src} -> {work / src.name}")
    elif src != work / src.name and not filecmp.cmp(src, work / src.name, shallow=False):
        sys.exit(f"different image already named {work / src.name}; rename the source")
    src = work / src.name
    stem = free_stem(work, a.prefix + src.stem + getattr(a, "suffix", ""))
    psd, clean, final = work / f"{stem}.psd", work / f"{stem}_clean.png", work / f"{stem}_final.jpg"
    assert src not in (psd, clean, final)

    d = info(src)
    src_st = still_stats(src)
    # --region (user 2026-11-07: /thumbnail <image> <region> ...) decides; none -> the old file-name rule.
    africa = a.region == "africa" if a.region else "_africa_" in src.stem.lower()
    if africa:
        TARGET.update(AFRICA_TARGET)
    ev0, vib0 = look_delta(src_st)
    wb = auto_wb(src_st, keep_warm=africa) if a.wb == "auto" else [int(v) for v in a.wb.split(",")]
    ev = round(clamp(ev0, -0.3, 0.9), 2) if a.exposure is None else a.exposure
    vib = int(clamp(vib0, 0, 60)) if a.vibrance is None else a.vibrance
    warm = a.warm if a.warm is not None else (AFRICA["warm"] if africa else 0)
    a.bg_ev = a.bg_ev if a.bg_ev is not None else (AFRICA["bg_ev"] if africa else 0.0)
    a.yellow_sat = a.yellow_sat if a.yellow_sat is not None else (AFRICA["yellow_sat"] if africa else -5)
    for k, dflt in (("green_sat", 0), ("gamma", 1.1), ("curve", 6)):  # None = not passed; a typed value always wins
        if getattr(a, k) is None:
            setattr(a, k, AFRICA[k] if africa else dflt)
    if a.no_color:  # frozen, ex-himalaya (user 2026-11-11): light (+ --curve) only, colour layers stay neutral
        wb, warm, vib, a.yellow_sat, a.green_sat = [0, 0, 0], 0, 0, 0, 0
    x, y, cw, ch = [int(v) for v in a.crop.split(",")] if a.crop else crop_169(d["width"], d["height"])
    global W, H
    W, H = cw, ch
    zoom = W / REF_W
    lay = scale_layout(lay, zoom)
    a.bottom = round(a.bottom * zoom)
    a.size = a.size and round(a.size * zoom)
    a.stroke = None if a.stroke is None else round(a.stroke * zoom)
    # B: YOLO + SAM (~10 s cold) run in a thread while PhotoCraft grades in its own process.
    tmp = tempfile.TemporaryDirectory()
    mask = Path(tmp.name) / "subject.png"
    mask_job = (ThreadPoolExecutor(1).submit(subject_mask, src, (x, y, cw, ch), mask)
                if "over" in lay and not a.title_front else None)
    for k in ("stroke", "line"):  # None = not passed -> the layout's default
        if getattr(a, k) is None:
            setattr(a, k, lay[k])
    lines = a.text.replace("\\n", "\n").split("\n")
    size = a.size or fit_size(lines, lay)
    lead = int(size * 1.15)
    tx0, ty0, tx1, ty1 = lay["title"]
    gap, thick = size // 4, max(8, size // 13)  # RED_LINE under the headline (user 2026-10-15)
    if lay["anchor"] == "bottom":
        # Bottom of the last element (red line, else text) sits a.bottom px above the frame edge (user 2026-10-15:
        # lower; default 108 = the text's left margin). Glyph bottom ~ box top + 0.76*size (Montserrat Black caps).
        ty1 = H - a.bottom
        ty0 = ty1 - (gap + thick if a.line != "none" else 0) - int(0.76 * size) - (len(lines) - 1) * lead
    logo_cmds, scale = place(logo, lay["logo"], "LOGO")
    c = a.curve
    # Feathered (~2.5 % of W): a hard-edged subject mask that leaks into a flat blurred sky printed a visible patch
    # through SHARPEN_SUBJECT / SUBJECT_POP (chann2_thumb, 2026-11-26).
    subject = [("select.subject", None), ("select.modify.feather", {"radius": round(W * 0.025)})]
    # Light shadow (user 2026-10-15), on the headline and the red line.
    shadow = ("layer.layerStyle.dropShadow", {"color": "#000000", "opacity": a.shadow, "distance": int(max(3, size // 30) * a.shadow / 40),
                                              "size": int(max(6, size // 12) * a.shadow / 40), "add": True})

    cmds = [("image.crop", {"x": x, "y": y, "width": cw, "height": ch, "targetWidth": W, "targetHeight": H}),
            *named("layer.duplicate", None, "SHARPEN_SUBJECT"),
            *subject, ("filter.sharpen.unsharpMask", {"amount": a.sharpen, "radius": 1.2, "threshold": 3}),
            ("select.deselect", None),
            *named("layer.newAdjustmentLayer.colorBalance", {"midtones": wb},
                   "WB_NEUTRAL"),
            *(named("layer.newAdjustmentLayer.photoFilter", {"filter": "warming85", "density": warm}, "WARM")
              if warm else []),
            *named("layer.newAdjustmentLayer.exposure", {"exposure": ev, "gamma": a.gamma}, "BRIGHTNESS"),
            *named("layer.newAdjustmentLayer.curves", {"points": [[0, 0], [64, 64 - c], [192, 192 + c], [255, 255]]},
                   "CURVE_GLOBAL"),
            *named("layer.newAdjustmentLayer.hueSaturation",
                   {"yellows": {"saturation": a.yellow_sat}, "greens": {"saturation": a.green_sat}}, "HSL_YELLOW_GREEN"),
            *named("layer.newAdjustmentLayer.vibrance", {"vibrance": vib, "saturation": vib // 2}, "VIBRANCE")]
    pop = [*subject, *named("layer.newAdjustmentLayer.exposure", {"exposure": a.subject_ev}, "SUBJECT_POP"),
           *subject, ("select.inverse", None),
           *named("layer.newAdjustmentLayer.exposure", {"exposure": a.bg_ev}, "BG_DARKEN"),
           *subject, ("select.inverse", None),
           *named("layer.newAdjustmentLayer.hueSaturation", {"saturation": a.bg_sat}, "BG_DESAT"),
           ("select.deselect", None)]
    post = [
            ("layer.newFillLayer.gradient", {"from": "#ffffff", "to": "#000000", "style": "radial"}),
            ("layer.setProps", {"name": "VIGNETTE", "blend": "Multiply", "opacity": a.vignette}),
            ("file.placeEmbedded", {"path": str(ASSETS / f"layout-{a.layout}-guide.png"), "scale": round(100 * zoom, 2),
                                    "center": [W // 2, H // 2]}),
            ("layer.setProps", {"name": "SAFE_GUIDE", "visible": False}),
            *logo_cmds,
            *([*place(BADGE, lay["badge"], "BADGE")[0], shadow] if "badge" in lay else []),
            *[cmd for name, text, font, style, pt, track, color, y in lay.get("over", []) for cmd in (
                ("type.create", {"box": [tx0, y, tx1 - tx0, pt * 2], "text": text, "name": name, "font": font,
                                 "fontStyle": style, "size": pt, "tracking": track, "color": color, "align": "center"}),
                shadow)],
            ("type.create", {"box": [tx0, ty0, tx1 - tx0, max(ty1 - ty0, lead * len(lines) + size // 3)], "text": "\n".join(lines), "name": "HEADLINE",
                             "font": a.font or lay["font"][0], "fontStyle": a.font_style or lay["font"][1], "size": size,
                             "leading": lead, "color": a.color, "align": lay["align"]}),
            *([("layer.layerStyle.gradientOverlay", {"from": lay["gradient"][1], "to": lay["gradient"][0],
                                                     "style": "linear", "angle": 90, "add": True})]
              if "gradient" in lay else []),
            *([("layer.layerStyle.stroke", {"size": a.stroke, "position": "outside", "color": "#000000"})]
              if a.stroke > 0 else []),
            shadow]
    warns = []
    try:
        res = run(src, cmds + pop + post, psd)
    except SystemExit as e:
        if "no selection" not in str(e):
            raise
        # select.subject found no animal (thumb_6_1, 2026-10-19) -> global grade only, no SUBJECT_POP/BG_* layers
        res = run(src, cmds[:3] + cmds[3 + len(subject) + 2:] + post, psd)  # drop subject + sharpen + deselect
        warns.append("select.subject found no subject: SUBJECT_POP/BG_DARKEN/BG_DESAT skipped")
    warns = sorted({*warns, *(w for r in res for w in r.get("warnings", []))})
    tb = next((r["result"].get("bounds") for r in reversed(res) if r.get("command") == "type.create"), None)  # HEADLINE = last
    if tb and (tb[2] > tx1 or tb[3] + (gap + thick if a.line != "none" else 0) > ty1 + 8):  # run results give x0,y0,x1,y1 (info gives x,y,w,h)
        warns.append(f"headline overflows title box {lay['title']}: bounds {tb} -> lower --size")
    # Second pass on the PSD (needs the real text bounds / the subject mask), all in one open + save
    edits = []
    if a.line != "none" and tb:
        edits += [("select.rect", {"x": tb[0], "y": tb[3] + gap, "width": tb[2] - tb[0], "height": thick}),
                  *named("layer.newFillLayer.solidColor", {"color": a.line}, "RED_LINE"), shadow,
                  ("select.deselect", None)]
    if lay.get("fade") and tb:  # HEADLINE mask: white (solid) at fade[0], black (clear) at fade[1] of the glyph height
        f0, f1 = (round(tb[1] + f * (tb[3] - tb[1])) for f in lay["fade"])
        edits += [("layer.select", {"name": "HEADLINE"}), ("layer.layerMask.revealAll", None),
                  ("paint.gradient", {"from": [W // 2, f0], "to": [W // 2, f1], "colors": ["#ffffff", "#000000"],
                                      "target": "mask"})]
    if mask_job and not mask_job.result():
        warns.append("no animal found: title stays in front of the image")
    elif mask_job:  # TITLE group BEHIND the main subject: masked by the inverse subject_mask
        title = [n for n, *_ in lay["over"]] + ["HEADLINE"]
        edits += [("layer.select", {"name": title[0]}),
                  *[("layer.select", {"name": n, "mode": "add"}) for n in title[1:]],
                  ("layer.groupLayers", {"name": "TITLE"}),
                  *named("file.placeEmbedded", {"path": str(mask), "scale": 100, "center": [W // 2, H // 2]},
                         "SUBJECT_MASK"),
                  ("select.loadLuminosity", None), ("layer.delete", None),
                  ("select.modify.feather", {"radius": 3}), ("select.inverse", None),
                  ("layer.select", {"name": "TITLE"}), ("layer.layerMask.revealSelection", None),
                  ("select.deselect", None)]
    if edits:
        edit_psd(psd, edits)
    tmp.cleanup()

    ids = {l["name"]: l["id"] for l in info(psd)["layers"]}
    q = render_final(psd, final)
    if a.exposure is None and a.vibrance is None:  # one measured correction toward TARGET
        dev, dvib = look_delta(still_stats(final))
        dvib = 0 if a.no_color else dvib
        if abs(dev) > 0.1 or abs(dvib) > 6:
            ev, vib = round(clamp(ev + dev, -0.3, 1.2), 2), int(clamp(vib + dvib, 0, 80))
            edit_psd(psd, [("layer.setAdjustment", {"layer": ids["BRIGHTNESS"], "exposure": ev, "gamma": a.gamma}),
                           ("layer.setAdjustment", {"layer": ids["VIBRANCE"], "vibrance": vib,
                                                    "saturation": vib // 2})])
            ids = {l["name"]: l["id"] for l in info(psd)["layers"]}
            q = render_final(psd, final)  # replaces this run's own output
    run(psd, [("layer.setProps", {"layer": ids[n], "visible": False})
              for n in ("LOGO", "BADGE", "TITLE", "HEADLINE", "RED_LINE") if n in ids], clean)
    fs = still_stats(final)
    print(json.dumps({"folder": str(work), "psd": psd.name, "clean": clean.name, "final": final.name,
                      "final_quality": q, "final_mb": round(final.stat().st_size / 1e6, 2), "crop": [x, y, cw, ch], "layout": a.layout, "size_pt": size, "logo_scale": scale,
                      "wb": wb, "warm": warm, "exposure": ev, "vibrance": vib, "headline_bounds": tb, "warnings": warns,
                      "final_vs_target": {"p50": [fs["luma_p1_p10_p50_p90_p99"][2], TARGET["p50"]],
                                          "sat": [fs["sat_mean"], TARGET["sat"]]},
                      "final_stats": fs}, ensure_ascii=False))


def selftest():
    assert crop_169(1920, 1080) == (0, 0, 1920, 1080)
    assert crop_169(1672, 941) == (0, 0, 1672, 940)  # thumb_1.png
    assert crop_169(2000, 2000) == (0, 437, 2000, 1125)  # square -> top/bottom trimmed
    assert crop_169(4000, 1000) == (1111, 0, 1777, 1000)  # very wide -> sides trimmed
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        assert free_stem(t, "thumb_1") == "thumb_1"
        (t / "thumb_1_final.jpg").touch()
        assert free_stem(t, "thumb_1") == "thumb_1_v2"
        (t / "thumb_1_v2.psd").touch()
        assert free_stem(t, "thumb_1") == "thumb_1_v3"
    v = Path(r"D:\Chann_1_x\africa_051126_1")
    assert video_dir(v / "thumb.png") == v and video_dir(v / "thumb" / "thumb.png") == v
    assert video_dir(Path(r"D:\Thumbs\thumb\thumb.png")) is None
    assert fit_size(["SHORT"], LAYOUT["A"]) == 300  # capped
    assert fit_size(["A" * 40, "B"], LAYOUT["A"]) < 100
    assert 330 <= fit_size(["[SHORT MAIN TITLE]"], LAYOUT["B"]) <= 340  # the guide's title width
    b8k = scale_layout(LAYOUT["B"], 2)  # 8K source: same layout, twice the px / pt
    assert b8k["title"] == (600, 800, 7080, 1600) and b8k["over"][0][4] == 180
    assert 660 <= fit_size(["[SHORT MAIN TITLE]"], b8k) <= 680
    st = lambda p50, sat: {"luma_p1_p10_p50_p90_p99": [0, 0, p50, 0, 0], "sat_mean": sat}  # noqa: E731
    assert look_delta(st(TARGET["p50"], TARGET["sat"])) == (0, 0)  # on target -> no change
    ev, vib = look_delta(st(0.25, 0.36))  # thumb_1 v2: darker + duller -> brighten + saturate
    assert 0.8 < ev < 1.1 and 40 < vib < 50, (ev, vib)
    assert auto_wb({"midtone_rgb": [0.441, 0.392, 0.303]}) == [-5, 0, 8]  # thumb_1 yellow cast
    assert auto_wb({"midtone_rgb": [0.4, 0.4, 0.4]}) == [0, 0, 0]
    assert auto_wb({"midtone_rgb": [0.37, 0.45, 0.34]}) == [1, 0, 5]  # look-ref: green kept
    assert auto_wb({"midtone_rgb": [0.661, 0.532, 0.307]}, keep_warm=True) == [0, 0, 0]  # thumb_africa_1: stays golden
    assert auto_wb({"midtone_rgb": [0.35, 0.40, 0.50]}, keep_warm=True)[2] < 0  # cool cast still fixed
    assert look_delta(st(0.5, 0.7))[0] < 0 and look_delta(st(0.5, 0.7))[1] < 0  # brighter/more vivid -> pull back
    print("selftest ok")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stats")
    s.add_argument("image")
    s.add_argument("--out-dir", default=r"D:\Thumbs")
    s.set_defaults(fn=cmd_stats)
    f = sub.add_parser("finish")
    f.add_argument("image")
    f.add_argument("--text", required=True, help=r"headline; \n = line break")
    f.add_argument("--logo", required=True)
    f.add_argument("--prefix", default="", help="output name prefix, e.g. chann1_ (logo ava1)")
    f.add_argument("--region", choices=["amazon", "africa", "frozen", "himalaya", "ocean"],  # himalaya = old frozen
                   help="look: africa = AFRICA defaults, the others = the default look")
    f.add_argument("--layout", choices=["A", "B"], default="A",
                   help="A: headline + red line bottom-left, logo top-left; B: Territorios Salvajes title behind "
                        "the subject, logo top-right, 4K badge bottom-left")
    f.add_argument("--title-front", action="store_true",
                   help="layout B: title in front, no subject mask (the mask picked the wrong animal)")
    f.add_argument("--title-y", type=int, default=0,
                   help="layout B: move the whole TITLE block px (at 3840), - = up, + = down")
    f.add_argument("--fade", help="layout B HEADLINE fade 'start,end' (glyph height 0..1, default 0.35,1), 'none' = off")
    f.add_argument("--out-dir", default=r"D:\Thumbs")
    f.add_argument("--crop", help="x,y,w,h in source px (16:9); default centred")
    f.add_argument("--font", help="default Montserrat (A) / Oswald (B)")
    f.add_argument("--font-style", help="default Black (A) / Bold (B)")
    f.add_argument("--size", type=int, help="pt at 3840 wide; default fits the title box")
    f.add_argument("--color", default="#ffffff", help="headline colour (B: under the gold gradient)")
    # User 2026-10-15: thin black outline (or none), shadow keeps the headline readable.
    f.add_argument("--stroke", type=int, help="outline px at 3840 wide, 0 = none; default 3 (A) / 0 (B)")
    f.add_argument("--shadow", type=int, default=40, help="headline/line drop-shadow opacity %%, 0-100")
    f.add_argument("--bottom", type=int, default=108, help="layout A: px (at 3840) from the frame bottom to the line")
    f.add_argument("--line", help="RED_LINE colour under the headline, 'none' = no line; default red (A) / none (B)")
    # Defaults: user 2026-10-15 wants bright, vivid colour like references/look-ref.png -> no background darkening
    # or desaturation, light vignette; BRIGHTNESS/VIBRANCE auto-target TARGET unless given.
    f.add_argument("--wb", default="auto", help="colorBalance midtones c-r,m-g,y-b; auto = neutralise R/B cast")
    f.add_argument("--warm", type=int, help="WARM photo filter (warming85) density 0-100; default 26 when the "
                                            "file name has _africa_, else 0")
    f.add_argument("--exposure", type=float, help="BRIGHTNESS EV; default auto toward look-ref")
    f.add_argument("--gamma", type=float, help="BRIGHTNESS gamma (>1 lifts shadows); default 1.1, africa 1.3")
    f.add_argument("--vibrance", type=int, help="VIBRANCE (saturation = half); default auto toward look-ref")
    f.add_argument("--curve", type=int, help="S-curve strength (0 = flat); default 6, africa 3")
    f.add_argument("--yellow-sat", type=int, help="HSL yellows saturation; default -5, africa +12")
    f.add_argument("--green-sat", type=int, help="HSL greens saturation; default 0, africa +10")
    f.add_argument("--subject-ev", type=float, default=0.15)
    f.add_argument("--bg-ev", type=float, help="BG_DARKEN EV; default 0, africa -0.15")
    f.add_argument("--bg-sat", type=int, default=0)
    f.add_argument("--no-color", action="store_true", help="WB/WARM/HSL/VIBRANCE neutral; exposure stays auto")
    f.add_argument("--sharpen", type=int, default=60, help="unsharp amount on subject")
    f.add_argument("--vignette", type=float, default=0.06, help="VIGNETTE layer opacity 0..1")
    f.set_defaults(fn=cmd_finish)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
