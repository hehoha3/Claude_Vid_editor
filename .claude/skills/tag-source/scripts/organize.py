"""Rename + file the tagged AI clips of D:\\AI_video\\_check (--africa: D:\\AI_video\\_africa\\_check) into species folders (dry-run by default).

    .venv/Scripts/python .claude/skills/tag-source/scripts/organize.py            # dry-run: print the plan
    .venv/Scripts/python .claude/skills/tag-source/scripts/organize.py --apply    # move, verify every file
    .venv/Scripts/python .claude/skills/tag-source/scripts/organize.py --rename-stay [--apply]   # rename the clips that stay in _check
    .venv/Scripts/python .claude/skills/tag-source/scripts/organize.py --selftest

Every clip in _check is handled (shot_*, generator names like media-generation-anteater-007); --shot-only = only shot_*.*. A clip stays in _check when it cannot be filed: no tags,
sure=false, a blocking issue (morph, unnatural, logo, watermark, text, dark, blur) or no folder for its species.
Name: <species>_<caption keywords>-<shot size>.mp4 (same style as the existing files), -2 / -3 on a clash.
file_into(root, items) is the same filing for given files only (process_ai_video.py / hide_logo.py --location): not
filed -> root\\_check, 'needs tagging'. Same drive -> Path.rename (atomic); other drive -> temp copy beside the
destination, hash check, rename. Never overwrites; Z: is only read / copied. Run scan-source afterwards (hash keys keep the tags).
"""
import json, os, re, shutil, sys
from pathlib import Path

WS = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(WS), str(Path(__file__).resolve().parents[2] / "scan-source/scripts")]
from scan_source import ROOTS, fast_hash, index_of, probe, save  # noqa: E402
ROOT = ROOTS["ai"][0]  # config.toml paths.ai_video
CHECK = ROOT / "_check"
AFRICA = ROOTS["africa_ai_check"][0]
BLOCK = {"morph", "unnatural", "logo", "watermark", "text", "dark", "blur"}
ALIAS = {"arapaima": "fish", "scarlet macaw": "bird", "buffalo": "forest_buffalo", "caiman": "crocodile_caiman", "crocodile": "crocodile_caiman", "howler monkey": "howler",
         "african buffalo": "forest_buffalo", "piglet": "red_river_hog", "pink river dolphin": "dolphin", "red squirrel": "squirrel",
         "dung beetle": "insects", "egret": "bird", "swallow": "bird",
         "toucan": "toucan-bird","giant otter": "otter", "river otter": "otter", "antelope": "deer",
         "muntjac": "deer", "red brocket deer": "brocket_deer", "brocket deer": "brocket_deer", "giant anteater": "anteater", "tapir calf": "tapir", "hippo calf": "hippo",
         "harpy eagle chick": "eagle", "python": "snake", "viper": "snake", "parrot": "bird", "macaw": "bird",
         "hornbill": "bird", "kingfisher": "bird", "songbird": "bird", "heron": "bird", "owl": "bird",
         "beetle": "insects", "termite": "insects", "ladybug": "insects", "bee": "insects", "wasp": "insects",
         "millipede": "insects", "praying mantis": "insects", "grasshopper": "insects", "tarantula": "spider",
         "piranha": "fish", "caracal": "wild_cat", "duiker": "red_duiker", "golden cat": "wild_cat", "wild cat": "wild_cat", "macaque": "monkey", "tamarin": "monkey"}
# --africa (user 2026-10-22): D:\AI_video\_africa\_check -> D:\AI_video\_africa\<species>; tag names -> those folders
ALIAS_AFRICA = {"african wild dog": "wild_dog", "lioness": "lion", "cape buffalo": "buffalo", "african buffalo": "buffalo",
                "water buffalo": "buffalo", "spotted hyena": "hyena", "brown hyena": "hyena", "thomson's gazelle": "gazelle",
                "gemsbok": "oryx", "lechwe": "red_lechwe", "banded mongoose": "mongoose", "yellow mongoose": "mongoose",
                "dwarf mongoose": "mongoose", "puff adder": "snake", "black mamba": "snake", "python": "snake",
                "dung beetle": "insects", "grasshopper": "insects", "termite": "insects",
                **{a: "antelope" for a in ("dik-dik", "klipspringer", "bushbuck", "kob", "puku", "waterbuck", "sitatunga",
                                           "reedbuck", "sable antelope", "roan antelope", "steenbok", "duiker")},
                **{b: "bird" for b in ("guineafowl", "guinea fowl", "oxpecker", "weaver", "egret", "cattle egret", "dove",
                                       "hawk", "heron", "kori bustard", "sacred ibis", "ibis", "lapwing", "goose",
                                       "egyptian goose", "crow", "pigeon", "stork", "yellow-billed stork", "hornbill",
                                       "kingfisher", "bee-eater", "roller")}}
LAST = {"monkey", "eagle", "frog", "snake", "ant", "butterfly", "bird", "fish", "spider"}  # "spider monkey" -> monkey
LAST_TO = {"ant": "insects"}
STOP = set("a an the of on in at to and with its it is from into over under by for as near while then "
           "camera shot view close up wide medium aerial".split())


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def folder_for(sp, setting, folders, root):
    if not sp:  # landscape -> landscape/<setting>
        sub = next((s for s in setting if (root / "landscape" / s).is_dir()), None)
        return f"landscape/{sub}" if sub else None
    main = sp[0].replace("_", " ")
    last = main.split()[-1]
    alias = {**ALIAS, **ALIAS_AFRICA} if root == AFRICA else ALIAS
    for c in (main.replace(" ", "_"), slug(main), alias.get(main), LAST_TO.get(last), last if last in LAST else None):
        if c and c in folders:
            return c
    return None


def name_for(sp, t):
    words = [w for w in re.findall(r"[a-z]+", t["caption"].lower()) if w not in STOP]
    spw = set(" ".join(sp).replace("_", " ").split())
    words = [w for w in words if w not in spw][:6]
    head = slug(sp[0]) if sp else "landscape"
    return f"{head}_{'-'.join(words)}-{(t.get('shot_size') or 'medium').replace('_', '-')}"


ALLOW_UNSURE = False


def free(d, base, ext, taken=(), me=None):
    """First of d/base.ext, d/base-2.ext ... that is `me` (already there) or neither on disk nor taken."""
    n, i = d / f"{base}{ext}", 2
    while n != me and (n.exists() or n in taken):
        n, i = d / f"{base}-{i}{ext}", i + 1
    return n


def plan(items, folders, root):
    """items [(file, tags | reason it cannot be filed)] -> moves [(file, dest)], stay [(file, why)]."""
    moves, stay, taken = [], [], set()
    for p, t in items:
        t, why = ({}, t) if isinstance(t, str) else (t or {}, None)
        why = why or ("no tags" if not t.get("caption") else "sure=false" if not t.get("sure", True) and not ALLOW_UNSURE
                      else ",".join(sorted(BLOCK & set(t.get("issues", [])))))
        cap = t.get("caption", "").strip().lower()  # bare-setting captions ("canopy") name the landscape folder
        dest = None if why else folder_for(t.get("species", []), t.get("setting", []) + [{"undergrowth": "forest_floor"}.get(cap, cap)], folders, root)
        if not dest:
            stay.append((p, why or f"no folder for {t.get('species') or t.get('setting')}"))
            continue
        n = free(root / dest, name_for(t.get("species", []), t), p.suffix, taken, p)
        taken.add(n)
        moves.append((p, n))
    return moves, stay


def checked(clips, every=False):
    """Index entries directly in ROOT/_check (every=False: shot_* only) -> [(file, tags)]."""
    return [(ROOT / c["path"], c.get("tags")) for c in clips if (p := Path(c["path"])).parts[0] == "_check"
            and len(p.parts) == 2 and (every or p.stem.startswith("shot_"))]


def read_only(p):
    """User rule 2026-10-11: Z: (the NAS, also seen as a \\\\server\\share path) is READ + COPY only."""
    return Path(p).drive.upper() == "Z:" or str(p).startswith("\\\\")


def put(src, dst, origin):
    """Commit the verified file src at dst, never over another file (dst == origin: replaces it). Other drive or a
    read-only src: copy to a temp beside dst, hash check, rename. Then src / origin are removed (never read-only).
    -> None | note."""
    src, dst, origin = Path(src), Path(dst), Path(origin)
    assert not read_only(dst), f"refusing to write on read-only drive: {dst}"
    if src == dst:
        return None
    assert dst == origin or not dst.exists(), f"refusing to overwrite {dst}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = src
    if src.drive.upper() != dst.drive.upper() or read_only(src):
        tmp = dst.with_name(f"{dst.stem}.processing{dst.suffix}")
        shutil.copy2(src, tmp)
        if fast_hash(tmp) != fast_hash(src):
            tmp.unlink()
            raise OSError(f"copy differs from {src}")
    try:
        os.replace(tmp, dst) if dst == origin else tmp.rename(dst)
    except OSError:
        if tmp != src:
            tmp.unlink(missing_ok=True)
        raise
    for f in {src, origin} - {dst}:
        try:
            if f.exists() and not read_only(f):
                f.unlink()
        except PermissionError:
            return f"source kept (in use): {f}"
    return None


def file_into(root, items, apply=True):
    """items [(origin, tags | reason, file)]; file = the verified output of origin (or origin itself). Filed by the
    tags to root/<folder>/<name>; no tags / a gate fails -> root/_check (the tag-source queue). apply: commit with
    put(), origin removed after. -> [(origin, final | None, 'done' | 'needs tagging' | 'failed', why | note)]"""
    root = Path(root)
    folders = {p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("_")} if root.is_dir() else set()
    moves, stay = plan([(Path(o), t) for o, t, _ in items], folders, root)
    taken = {d for _, d in moves}
    out = [(o, d, "done", None) for o, d in moves]
    for o, why in stay:
        taken.add(d := free(root / "_check", o.stem, o.suffix, taken, o))
        out.append((o, d, "needs tagging", why))
    if apply:
        src = {Path(o): Path(f) for o, _, f in items}
        for k, (o, d, st, why) in enumerate(out):
            try:
                note = put(src[o], d, o)
                out[k] = (o, d, st, ", ".join(x for x in (why, note) if x) or None)
            except (OSError, AssertionError) as e:   # nothing overwritten, origin kept
                out[k] = (o, None, "failed", str(e)[-200:])
    return out


def home(p):
    """Root of the deepest scan-source index that holds p (None: not indexed)."""
    return max((r for r, _, _ in ROOTS.values() if r in Path(p).parents), key=lambda r: len(r.parts), default=None)


def _index(r, cache):
    if r not in cache:
        p = index_of(r) if r else None
        cache[r] = json.loads(p.read_text("utf-8")) if p and p.exists() else None
    return cache[r]


def tags_of(files):
    """{file: (content id, tags | None)} from the scan-source index of each file's root (keys = content hash)."""
    cache, out = {}, {}
    for f in map(Path, files):
        cid, idx = fast_hash(f), _index(home(f), cache)
        out[f] = (cid, ((idx or {}).get("clips", {}).get(cid) or {}).get("tags"))
    return out


def follow(moves):
    """[(origin, old content id, final file)]: the index entry (tags) moves from origin's root to final's under the
    new content hash, path and probe; the YOLO cache and clip ledgers follow the id. -> {final: summary}"""
    cache, dirty, out = {}, set(), {}
    yp = WS / ".work" / "library" / "yolo.json"
    yolo = json.loads(yp.read_text("utf-8")) if yp.exists() else {}
    leds = {p: p.read_text("utf-8") for p in (WS / ".work" / "doc_edit" / "ledgers").glob("*.json")}
    old_leds = dict(leds)
    for origin, old, final in moves:
        final, where = Path(final), []
        new, a, b = fast_hash(final), _index(home(origin), cache), _index(home(final), cache)
        if a and b is not None and old in a["clips"]:
            b["clips"][new] = {**a["clips"].pop(old), **probe(final), "path": str(final.relative_to(home(final)))}
            dirty |= {home(origin), home(final)}
            where.append("index")
        if old in yolo and old != new:
            yolo[new] = yolo.pop(old)
            where.append("yolo cache")
        for p, t in leds.items():
            if old in t and old != new:
                leds[p] = t.replace(old, new)
                where.append(f"ledger {p.stem}")
        out[final] = f"id {old} -> {new} ({', '.join(where) or 'not indexed'})"
    for r in dirty:
        save(r, next(k for x, k, _ in ROOTS.values() if x == r), cache[r])
    if any("yolo cache" in v for v in out.values()):
        yp.write_text(json.dumps(yolo, separators=(",", ":")), "utf-8")
    for p, t in leds.items():
        if t != old_leds[p]:
            p.write_text(t, "utf-8")
    return out


def main(apply, every=False):
    d = json.loads(index_of(ROOT).read_text("utf-8"))["clips"]
    items = [(p, t, p) for p, t in checked(d.values() if isinstance(d, dict) else d, every)]
    out = file_into(ROOT, items, apply=False)
    moves = [(o, f) for o, f, st, _ in out if st == "done"]
    by = {}
    for _, dst in moves:
        by[dst.parent.relative_to(ROOT).as_posix()] = by.get(dst.parent.relative_to(ROOT).as_posix(), 0) + 1
    print(f"move {len(moves)} -> {dict(sorted(by.items()))}")
    for s, dst in moves[:8]:
        print(f"  {s.name} -> {dst.relative_to(ROOT)}")
    reasons = {}
    for *_, why in (x for x in out if x[2] != "done"):
        k = why.split(" [")[0] if why.startswith("no folder") else why
        reasons[k] = reasons.get(k, 0) + 1
    print(f"stay in _check {len(out) - len(moves)}: {reasons}")
    if not apply:
        print("dry-run: nothing moved (--apply to move)")
        return
    bad = [o.name for o, f, st, _ in file_into(ROOT, items) if st == "failed" or (st == "done" and (not f.exists() or o.exists()))]
    print(f"moved {len(moves) - len(bad)}/{len(moves)}; failed: {bad}")


def rename_stay(apply, every=False):
    """Rename leftover shot_* clips in _check in place (same name style, no species -> 'unknown')."""
    d = json.loads(index_of(ROOT).read_text("utf-8"))["clips"]
    ren, taken = [], set()
    for c in (d.values() if isinstance(d, dict) else d):
        p = Path(c["path"])
        t = c.get("tags") or {}
        if p.parts[0] != "_check" or len(p.parts) != 2 or not (every or p.stem.startswith("shot_")) or not t.get("caption"):
            continue
        taken.add(n := free(CHECK, name_for(t.get("species", []), t), p.suffix, taken))
        ren.append((CHECK / p.name, n))
    for a, b in ren[:6]:
        print(f"  {a.name} -> {b.name}")
    print(f"rename {len(ren)} in _check" + ("" if apply else " (dry-run, --apply to rename)"))
    if apply:
        bad = []
        for a, b in ren:
            assert a.exists() and not b.exists(), f"refusing: {a} / {b}"
            a.rename(b)
            if not b.exists() or a.exists():
                bad.append(a.name)
        print(f"renamed {len(ren) - len(bad)}/{len(ren)}; failed: {bad}")


def selftest():
    global read_only
    import tempfile
    folders = {"crocodile_caiman", "monkey", "insects", "eagle", "deer"}
    f = lambda sp, st=(): folder_for(sp, list(st), folders, ROOT)  # noqa: E731
    assert f(["caiman"]) == "crocodile_caiman" and f(["spider monkey"]) == "monkey"
    assert f(["leafcutter ant"]) == "insects" and f(["harpy eagle"]) == "eagle" and f(["caracal"]) is None
    assert f(["golden_cat"]) is None
    assert folder_for(["spotted hyena"], [], {"hyena"}, AFRICA) == "hyena" and folder_for(["spotted hyena"], [], {"hyena"}, ROOT) is None
    t = {"caption": "Spider monkey leaps between branches in the canopy at dawn", "shot_size": "close_up"}
    assert name_for(["spider monkey"], t) == "spider-monkey_leaps-between-branches-canopy-dawn-close-up"
    cl = [{"path": "_check\\shot_001.mp4", "tags": {"caption": "x", "sure": False, "species": ["caiman"]}},
          {"path": "_check\\shot_002.mp4", "tags": {"caption": "x", "sure": True, "issues": ["morph"], "species": ["caiman"]}},
          {"path": "_check\\named_clip.mp4", "tags": {"caption": "x", "sure": True, "species": ["caiman"]}}]
    m, s = plan(checked(cl), folders, ROOT)
    assert not m and [w for _, w in s] == ["sure=false", "morph"]
    m, s = plan(checked(cl, every=True), folders, ROOT)
    assert [d.parent.name for _, d in m] == ["crocodile_caiman"] and len(s) == 2
    # file_into on real temp files (path with spaces): name clash -> -2, never overwrite; holding; read-only source
    with tempfile.TemporaryDirectory(prefix="organize test ") as tmp:
        root, src = Path(tmp) / "out lib", Path(tmp) / "in box"
        (root / "crocodile_caiman").mkdir(parents=True)
        src.mkdir()
        (root / "crocodile_caiman" / "caiman_x-medium.mp4").write_bytes(b"other")
        tg = {"caption": "x", "sure": True, "species": ["caiman"]}
        a, b, c, z = (src / n for n in ("shot 1.mp4", "shot 2.mp4", "shot 3.mp4", "shot 4.mp4"))
        for k, p in enumerate((a, b, c, z)):
            p.write_bytes(b"clip%d" % k)
        out = {o.name: (d, st, why) for o, d, st, why in file_into(root, [(a, tg, a), (b, None, b), (c, "character sheet cut", c)])}
        assert out["shot 1.mp4"][0] == root / "crocodile_caiman" / "caiman_x-medium-2.mp4" and out["shot 1.mp4"][1] == "done"
        assert (root / "crocodile_caiman" / "caiman_x-medium.mp4").read_bytes() == b"other", "clash overwrote"
        assert out["shot 2.mp4"] == (root / "_check" / "shot 2.mp4", "needs tagging", "no tags")
        assert out["shot 3.mp4"][1:] == ("needs tagging", "character sheet cut")
        assert not (a.exists() or b.exists() or c.exists()) and out["shot 1.mp4"][0].read_bytes() == b"clip0"
        assert file_into(root, [(out["shot 2.mp4"][0], None, out["shot 2.mp4"][0])])[0][1] == root / "_check" / "shot 2.mp4"
        ro, read_only = read_only, lambda p: Path(tmp, "in box") in Path(p).parents   # in box = simulated Z:
        try:
            (_, d, st, _), = file_into(root, [(z, None, z)])
            assert st == "needs tagging" and d.read_bytes() == b"clip3" and z.read_bytes() == b"clip3", "read-only source touched"
            assert not list(root.rglob("*.processing*"))
        finally:
            read_only = ro
        assert file_into(Path(tmp) / "empty", []) == []
        d = out["shot 1.mp4"][0]
        assert follow([(a, "0" * 16, d)])[d].endswith("(not indexed)")   # temp files: nothing written
    print("selftest ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--africa" in sys.argv:  # same rules, Africa AI root (its own index, africa_ai_check; ALIAS_AFRICA by root)
        ROOT = AFRICA
        CHECK = ROOT / "_check"
    if "--frozen" in sys.argv:  # user 2026-11-12: D:\AI_video\_frozen\_check -> _frozen\<species> (frozen_ai_check)
        ROOT = ROOTS["frozen_ai_check"][0]
        CHECK = ROOT / "_check"
    if "--allow-blur-dark" in sys.argv:  # file blur/dark clips too (issues stay in the tags)
        BLOCK -= {"blur", "dark"}
    ALLOW_UNSURE = "--allow-unsure" in sys.argv  # tiny subjects (ants) are always sure=false: file them if no blocking issue
    selftest() if "--selftest" in sys.argv else rename_stay("--apply" in sys.argv, "--shot-only" not in sys.argv) if "--rename-stay" in sys.argv         else main("--apply" in sys.argv, "--shot-only" not in sys.argv)  # every clip in _check by default (user 2026-10-18)
