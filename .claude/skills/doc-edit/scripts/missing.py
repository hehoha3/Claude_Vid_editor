"""doc-edit: Muse prompts for the slots plan.py marked s["muse"] (fa1 + fa2, user 2026-12-20): <= 42 story 1 slots
(plan.py muse_story1, vtypes.MUSE) + the intro shots the 66 s of Seedance cannot cover (plan.py intro_ai), one clip a
slot. The Seedance slots (plan.py intro_ai -> seedance.carve_intro) go to their own seedance-prompt.txt, in the
Seedance form (seedance.py: listing / blocks_of).

    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py <video>                 # list groups
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py <video> --check         # QC gates + preview
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py <video> --write         # QC, render prompts
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py --selftest

List mode groups the Muse slots by character tag + species + action + setting + light, with the story sentences of
the group and the other characters' footage status in them (coverage: a chase whose hunter is already OK needs only
the prey clips). Claude writes .work/doc_edit/<video>/prompts.txt by hand (user 2026-11-02: Claude, not Gemini; one
prompt per slot) + seedance.txt (seedance.py doc):
    ## G3
    prey_escape L>R | wide side-on 300mm telephoto pan | <place> | bright daylight   <- one clip = prompt k of the group
    - <what happens, English, one beat>                                         <- beats, untimed (the script times them)
    ## +harpy_eagle                           <- extra group (not a Muse slot, e.g. daily life)
Prompt k of a group = slot k of the group; clip length dur_s = the slot + 1 s, up to the whole second, min 4 s
(2 -> 4, 3.2 -> 5); beats per clip: < 5 s one, < 8 s up to two, else four.
Shot size (user 2026-12-14): medium-wide or wide only, named in the camera field (WIDE); no medium / close-up.
--check / --write run the QC gates (references/missing-prompts.md); --write refuses on errors and writes
<video>/missing-prompt.txt (Muse) + <video>/seedance-prompt.txt (Seedance, always written, empty when no slot): one block per prompt: label line 'shot_id | tc_in -> tc_out | dur_s s' + the prompt as one paragraph (prompt_rules.txt_text; the Seedance file: label + the form's lines). <video> = the work key, the video folder or its audios folder.
"""
import difflib, json, math, re, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / ".claude" / "skills" / "scan-source" / "scripts"))
from dvr_cowork.timecode import parse_clock as secs  # noqa: E402
sys.path.insert(0, str(Path(__file__).parent))
from plan import AGE_CAP, KILL, SEX_CAP, group_key, tc  # noqa: E402  the story-truth words plan.py checks, same in the prompts
from dvr_cowork.prompt_rules import NEG, PROMPT_FILES, SEEDANCE_FILE, SPEED, TAIL, dur_s, prompt_rows, txt_text, issues, paced, render as render_prompt, shot_id, shot_size  # noqa: E402
import seedance  # noqa: E402  its blocks close missing-prompt.txt (user 2026-12-14)
from dvr_cowork.vtypes import MUSE, ai_max, gens_of, region_id  # noqa: E402
# prompt format (user 2026-11-05, input/SKILL.md formula): header with the clip's own length + untimed beats; the
# shared TAIL (prompt_rules: moving animals, no stare-down, contact without gore, real speed) closes every prompt. 1h prompts carry no locks.
BEAT = re.compile(r"-\s+(.+)")
OLD_BEAT = re.compile(r"\d+(?:\.\d+)?-\d+(?:\.\d+)?s:")
MAX_BEATS = ((5, 1), (8, 2), (math.inf, 4))  # clip < 5 s: one readable beat; < 8 s: two; longer: four
ARROW = {"L>R": "→", "R>L": "←", "away_UR": "away ↗", "away_UL": "away ↖", "toward": "toward camera", "static": ""}
# QC gates (PLAN missing-prompt V2, user 2026-10-13)
# contact roles (user 2026-12-14): a hit, a takedown, a fight; their clips <= CONTACT_MAX s, at most 2 animals touching
CONTACT_ROLES = {"pounce_contact", "takedown_attempt", "struggle", "fight_clash", "kill_steal", "ambush_strike"}
ROLES = {"predator_burst", "prey_escape", "relationship_wide", "reaction", "obstacle", "reacquisition", "aftermath",
         "environmental_speed", "action", "establishing", "breakaway"} | CONTACT_ROLES
CONTACT_MAX = 6.0
VECS = {"L>R": "left to right", "R>L": "right to left", "away_UR": "away", "away_UL": "away", "toward": "toward",
        "static": None}
OPPOSITE = {"L>R": "right to left", "R>L": "left to right"}
BAD_MOVE = ("reverse", "backward", "turns around", "turning around", "u-turn", "mirrored", "flipped", "teleport",
            "orbit")  # slow motion: prompt_rules SLOWMO
BAD_ENV = ("snow", "alpine", "conifer", "pine", "autumn", "desert", "dust cloud", "dusty")
BAD_ENV_REGION = {"africa": ("snow", "alpine", "conifer", "pine", "autumn"),  # dry, dusty savanna is right there
                  "frozen": ("conifer", "pine", "autumn", "desert", "dust cloud", "dusty", "jungle", "rainforest")}  # snow / alpine are the biome
NO_GAIT = {"sloth": ("run", "sprint", "gallop", "charge"), "snake": ("run", "sprint", "leg", "gallop"),
           "python": ("run", "sprint", "leg", "gallop"), "anaconda": ("run", "sprint", "leg", "gallop"),
           "fish": ("run", "walk", "sprint")}
# a direction glued to a non-travel verb ("rises left to right", "motionless right to left"): written to pass the
# vector gate, it makes the generator slide a still animal (Gemini draft 2026-11-01); still animal = vector static.
# Gaze is fine ("crouches, watching left to right": eyeline), so look / watch / face / turn are not in the list, and
# the direction must sit in the same clause (no comma between)
STILL_DIR = re.compile(r"\b(?:rises?|rising|crouch\w*|rest\w*|motionless|remains?|stays?|reach\w*|lowers?|lowering|"
                       r"settles?|settling|sits?|sitting|freez\w*|frozen|stands? still|pauses?|listen\w*|lifts?|lifting)\b"
                       r"[^.,;]{0,30}?\b(?:from )?(?:left to right|right to left|away to (?:the )?upper (?:right|left))")
DUP = 0.9  # two prompts of one group this similar = the same shot twice
# user 2026-12-14: medium-wide (trung-xa) and wide (xa) only; never medium, medium close-up, close-up (trung, trung-cận, cận)
WIDE = re.compile(r"\b(?:extreme wide|very wide|wide|establishing|medium[- ](?:wide|long))\b", re.I)
CLOSE = re.compile(r"\b(?:(?:extreme |medium[- ])?close[- ]?ups?|close shot|close framing|tight(?:ly)? fram\w*|macro|"
                   r"medium shot|mid[- ]shot|detail shot|fills? the frame)\b", re.I)


def groups(slots, status="THIEU", pre="G"):
    g = defaultdict(list)
    for s in slots:
        if not (s["status"] == status or s.get("muse")) or s.get("seedance"):  # Seedance slots: their own blocks (seedance.blocks_of)
            continue
        g[group_key(s)].append(s)
    tag_of = lambda s: (re.match(r"\[([^\]]+)\]", s.get("need", "")) or [None, "-"])[1]  # noqa: E731
    out = []
    for i, (k, ss) in enumerate(sorted(g.items(), key=lambda kv: (kv[0][0] == "-", -len(kv[1]))), 1):
        sec = sum(s["dur"] for s in ss)
        lines = sorted({s["line"] for s in ss if "line" in s})
        # coverage: the other characters' footage in the same sentences (hunter OK -> only the prey is missing)
        others = Counter(f"{tag_of(s)}:{s['status']}" for s in slots
                         if s.get("line") in lines and tag_of(s) not in ("-", k[0]))
        # story truth of the slots (plan.py sex= / age= / out=) and what the library offered but the rules refused
        truth = {t: sorted({x for s in ss for x in s["filter"].get(t, [])}) for t in ("sex", "age", "out")}
        refused = sum((Counter(s.get("rej") or {}) for s in ss), Counter())
        out.append({"id": f"{pre}{i}", "status": status, "key": k, "truth": truth, "refused": dict(refused),
                    "slots": [s["slot"] for s in ss], "sec": round(sec, 1),
                    "durs": [s["dur"] for s in ss], "starts": [s.get("start") for s in ss],
                    "chunks": [[j] for j in range(len(ss))],  # one prompt = one slot (user 2026-12-17 / 20)
                    "clips": len(ss), "lines": lines, "others": dict(others),
                    "needs": list(dict.fromkeys(s["need"] for s in ss))})
    return out


def lint(species, role, vec, text, truth=None):
    """QC gates of one prompt line; returns the problems (empty = pass). truth = the group's sex / age / out."""
    errs, low = [], text.lower()
    pos = NEG.sub("", low)  # what the prompt asks for, without its "no ..." clauses
    for k, pats in (("sex", SEX_CAP), ("age", AGE_CAP)):
        for v in (truth or {}).get(k, []):
            if not re.search(pats[v], pos):  # the generator must be told: "a lioness", "a newborn calf"
                errs.append(f"truth: {k}={v} but the prompt never names it ({pats[v][4:40]}...)")
    if truth is not None and "kill" not in truth.get("out", []) and KILL.search(pos):
        errs.append(f"truth: '{KILL.search(pos)[0]}' shows an outcome the screenplay does not (no out=kill)")
    if role != "-":  # legacy lines have no role/vector
        if role not in ROLES:
            errs.append(f"role {role!r} not in {sorted(ROLES)}")
        if vec not in VECS:
            errs.append(f"travel vector {vec!r} not in {sorted(VECS)}")
        elif VECS[vec] and VECS[vec] not in low:
            errs.append(f"vector {vec} but the text never says '{VECS[vec]}'")
        if vec in OPPOSITE and OPPOSITE[vec] in pos:
            errs.append(f"vector {vec} contradicted by '{OPPOSITE[vec]}'")
    errs += [f"motion: '{w}'" for w in BAD_MOVE if w in pos]
    errs += [f"size: '{m[0]}' (medium-wide or wide only, user 2026-12-14)" for m in CLOSE.finditer(pos)]
    errs += [f"vector: '{m[0]}' gives a still action a direction (travel verb, or vector static)"
             for m in STILL_DIR.finditer(pos)]
    errs += [f"biome: '{w}'" for w in BAD_ENV if re.search(rf"\b{w}", pos)]
    for animal, gaits in NO_GAIT.items():
        if animal in species:
            errs += [f"biology: a {animal} does not '{w}'" for w in gaits if re.search(rf"\b{w}", pos)]
    name = species.split(",")[0].replace("_", " ")
    if name not in ("none", "-", "") and name not in low:
        errs.append(f"species '{name}' not named")
    return errs + issues(text)  # prompt_rules gates: no gore / stare-down / slow-mo / rear POV / oversat, animals moving


def slot_of(g, k):
    """Prompt k (0-based) of group g -> (slots, starts, timeline s) of its chunk (one slot). No chunk (an extra):
    ([], [], None)."""
    c = (g.get("chunks") or [])[k] if g and k < len(g.get("chunks") or []) else None
    if c is None:
        return [], [], None
    return [g["slots"][i] for i in c], [g["starts"][i] for i in c], round(sum(g["durs"][i] for i in c), 2)


def max_beats(seconds):
    return 4 if seconds is None else next(n for lim, n in MAX_BEATS if dur_s(seconds) < lim)


def check(p, gs):
    """QC every clip of prompts.txt; returns (errors, warnings). The quota is plan.py's (muse_story1 / intro_ai mark
    the slots): a group holds at most one prompt per slot."""
    errs, warns, by = [], [], {g["id"]: g for g in gs}
    for gid, rows in p.items():
        g = by.get(gid)
        sp = gid[1:] if gid.startswith("+") else g["key"][1]
        for n, r in enumerate(rows, 1):
            errs += [f"{gid}#{n}: {e}" for e in lint(sp, r["role"], r["vec"], r["text"], g and g.get("truth"))]
            if not WIDE.search(r["cam"]):
                errs.append(f"{gid}#{n}: camera '{r['cam'][:40]}' names no medium-wide / wide shot size "
                            f"({shot_size(r['cam']) or 'none'}); write 'medium-wide ...' or 'wide ...'")
            d = slot_of(g, n - 1)[2]
            if len(r["beats"]) > max_beats(d):
                errs.append(f"{gid}#{n}: {len(r['beats'])} beats for a {dur_s(d):g} s clip (max {max_beats(d)}: "
                            "one readable beat under 5 s, two under 8 s)")
            if sp != "none" and "sloth" not in sp and (e := paced(r["beats"])):
                errs.append(f"{gid}#{n}: {e}")
            if r["role"] in CONTACT_ROLES and d and dur_s(d) > CONTACT_MAX:
                errs.append(f"{gid}#{n}: {r['role']} on a {dur_s(d):g} s clip (contact clips <= {CONTACT_MAX:g} s: "
                            "bodies merge in longer ones); give it a build-up / chase role")
        if g and len(rows) < g["clips"]:
            warns.append(f"{gid}: {len(rows)} prompts for {g['clips']} slots (the rest -> footage at after-gen-vid)")
        for a in range(len(rows)):
            for b in range(a + 1, len(rows)):
                if difflib.SequenceMatcher(None, rows[a]["text"], rows[b]["text"]).ratio() >= DUP:
                    errs.append(f"{gid}#{a + 1} and #{b + 1}: near-duplicate prompts, give each a distinct role/framing")
        if g and len(rows) > g["clips"]:
            errs.append(f"{gid}: {len(rows)} prompts for {g['clips']} slots (one prompt a slot)")
        if sum(r["role"] == "relationship_wide" for r in rows) > 1:
            warns.append(f"{gid}: more than one two-species relationship_wide clip")
    return errs, warns


def render(r, seconds):
    """Full prompt of one clip for a timeline slot of `seconds` (None = unknown length: no number is printed)."""
    return render_prompt(r["cam"], r["place"], r["light"], r["beats"], dur_s(seconds) if seconds else None)


def parse_prompts(text):
    """prompts.txt -> {group: [clip]}; clip = role, vec, cam, place, light, beats and `text` (what the gates read:
    camera + place + light + beats, without the fixed header / tail). One clip = 'role vec | camera | place | light'
    and its beat lines '- ...'; the script times the beats to the slot's clip length."""
    p, cur, clip, errs = defaultdict(list), None, None, []

    def close():
        if clip:
            if not clip["beats"]:
                errs.append(f"prompts line {clip['line']}: a clip needs at least one '- ' beat")
            # "; " ends each field: a "not ..." clause (NEG) never swallows the next field ("not blown out young male lion")
            clip["text"] = "; ".join([clip["cam"], clip["place"], clip["light"]] + clip["beats"])
            p[cur].append(clip)

    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if s.startswith("## "):
            close(); clip = None
            cur = s[3:].strip()
        elif s and not s.startswith("#"):
            if not cur:
                errs.append(f"prompts line {n}: text before any '## G<n>' header"); continue
            if OLD_BEAT.match(s):
                errs.append(f"prompts line {n}: timed beat; write '- <beat>' (the script times beats to the slot)"); continue
            if m := BEAT.match(s):
                if clip:
                    clip["beats"].append(m[1].strip())
                else:
                    errs.append(f"prompts line {n}: beat before its 'role vec | camera | place | light' line")
                continue
            f = [x.strip() for x in s.split("|")]
            rv = f[0].split()
            if len(f) != 4 or len(rv) != 2 or not all(f):
                errs.append(f"prompts line {n}: need 'role vec | camera | place | light' (or a beat '- ...')"); continue
            if f[1].lower().startswith(("photorealistic", "cinematic")):
                errs.append(f"prompts line {n}: write only the camera, the fixed header is added"); continue
            close()
            clip = {"line": n, "role": rv[0], "vec": rv[1], "cam": f[1], "place": f[2], "light": f[3], "beats": []}
    close()
    assert not errs, "\n".join(errs)
    return p


def main(video, mode, rng=None):
    global BAD_ENV
    from dvr_cowork.videokey import video_key
    if Path(video).name.lower() == "audios":  # the audios folder, as plan.py / story.py take it
        video = str(Path(video).parent)
    if not ai_max(video):  # f_ footage film (user 2026-11-12): no AI prompts
        sys.exit(f"{Path(video).name} is a footage film (no AI): fill THIẾU with /doc-edit fill-THIEU or fallback-species")
    work = ROOT / ".work" / "doc_edit" / video_key(video)
    plan = json.loads((work / "plan.json").read_text("utf-8"))
    slots = plan["slots"]
    region = region_id(plan.get("region")) or "amazon"  # plans before 2026-10-20 have no region: amazon
    BAD_ENV = BAD_ENV_REGION.get(region, BAD_ENV)
    ss = [s for s in slots if s.get("seedance")]  # plan.py intro_ai: the intro's Seedance shots
    vdir = plan.get("video_dir") or video
    muse = "muse" in gens_of(vdir)
    slots = [s for s in slots if s.get("muse")]  # plan.py: story 1 (muse_story1) + the intro shots Seedance misses (intro_ai)
    if rng:  # --range=0:00-6:30: only Muse slots starting inside it
        a, b = (secs(x) for x in rng.split("-"))
        slots = [s for s in slots if a <= s.get("start", 0) < b]
    gs = groups(slots) if muse else []  # no Muse in this film: Seedance blocks only
    if mode == "list":
        lo, hi = MUSE["slot"]
        intro = [s for s in slots if s.get("intro")]
        print(f"{len(slots) - len(intro)} story 1 clips (max {MUSE['clips']}, slots of {lo:g}-{hi:g} s under the narrator that "
              f"the library lacks) + {len(intro)} intro clips (the shots Seedance misses), one prompt per slot, {len(gs)} groups"
              + ("" if gs else "; none marked: plan.json is older than 2026-12-17 or after-gen-vid ran -> plan.py again"))
        for g in gs:
            tag, sp, act, st, li = g["key"]
            print(f"{g['id']} [{tag}] sp={sp} act={act or '-'} set={st or '-'} light={li or '-'} | "
                  f"{len(g['slots'])} slots {g['sec']}s -> {g['clips']} clips | ## {','.join(map(str, g['lines']))} | "
                  f"others there: {g['others'] or '-'} | "
                  + "truth " + (" ".join(f"{t}={','.join(v)}" for t, v in g["truth"].items() if v) or "-")
                  + (f" | refused in library: {g['refused']}" if g["refused"] else "") + " | " + " / ".join(g["needs"][:4]))
            # clip k = prompt k: its slots joined by '+' (one beat per slot reads best), each slot its own part
            for k, (i,) in enumerate(g["chunks"], 1):  # the picture must say what the narrator says there
                s = next(x for x in slots if x["slot"] == g["slots"][i])
                print(f"     #{k} {tc(s['start'])} {s['dur']:g}s -> clip {dur_s(s['dur']):g}s | ## {s['line']} {s['need']}"
                      + (" | intro" if s.get("intro") else "") + (" | marked ai" if s.get("key") else ""))
    if mode == "list":
        print("\n".join(seedance.listing(ss, work)) if ss else "Seedance: no slot")
        return
    if not muse and not ss:
        print("no prompt for this film: nothing to write")
        return
    p = parse_prompts((work / "prompts.txt").read_text("utf-8")) if muse else {}
    ids = {g["id"] for g in gs}
    extra = [k for k in p if k.startswith("+")]
    assert set(p) - set(extra) <= ids, f"unknown groups in prompts.txt: {sorted(set(p) - set(extra) - ids)}"
    errs, warns = check(p, gs)
    vd = plan.get("video_dir", "")
    serrs, sblocks = seedance.blocks_of(ss, work, vd if vd and Path(vd).is_dir() else video, lint)
    errs += serrs
    by = {g["id"]: g for g in gs}
    for gid, rows in p.items():  # preview for the user's review, grouped by event
        g = by.get(gid)
        print(f"{gid} " + (f"[{g['key'][0]}] {g['key'][1]} ## {','.join(map(str, g['lines']))}" if g else gid[1:])
              + f" — {len(rows)} prompts: " + ", ".join(f"{r['role']} {r['vec']}" for r in rows))
    print("\n".join(["QC warnings:"] + warns) if warns else "QC warnings: none")
    if errs:
        raise SystemExit(f"{len(errs)} QC errors (fix prompts.txt, re-run):\n" + "\n".join(errs))
    print(f"QC: pass ({len(sblocks)} Seedance prompts, {sum(s['seedance']['clip'] for s in ss)} s)")
    if mode == "check":
        return
    missing = [g["id"] for g in gs if g["id"] not in p]
    sys.path.insert(0, str(Path(__file__).parent))
    import ledger  # video folder looked up in the workspaces (plan.json may hold a path from before a rename)
    vdir = Path(plan.get("video_dir", ""))  # plan.json knows the exact folder (same video name in two workspaces)
    out = (vdir if vd and vdir.is_dir() else ledger.find_video(video)) / PROMPT_FILES[0]
    # one row per prompt (user 2026-11-05): THIEU groups, then extras; rows keep the 19 schema columns, txt_text writes label + prompt
    order = [g["id"] for g in gs if g["id"] in p] + extra
    need = {s["slot"]: s for s in slots}
    table = []
    for gid in order:
        g = by.get(gid)
        sp = g["key"][1] if g else gid[1:]
        name = sp.split(",")[0].replace("_", " ")
        for k, r in enumerate(p[gid]):
            ids, starts, sec = slot_of(g, k)
            span = [f"{tc(a)} -> {tc(a + need[x]['dur'])}" for x, a in zip(ids, starts)]
            refused = ", ".join(f"{a} {b}" for a, b in (g or {}).get("refused", {}).items())
            table.append({
                "shot_id": shot_id(out.parent, len(table) + 1), "cluster": gid,
                "tc_in": span[0].split(" -> ")[0] if span else "", "tc_out": span[0].split(" -> ")[1] if span else "",
                "also": span[1:], "dur_s": dur_s(sec) if sec else "", "kind": "ai_generated",
                "animal": "" if name == "none" else name, "action": r["role"], "environment": r["place"],
                "time_of_day": r["light"], "shot_size": shot_size(r["cam"]), "camera_angle": r["cam"],
                "direction": ARROW.get(r["vec"], r["vec"]),
                "mo_ta": " / ".join(need[x]["need"] for x in ids) if ids else " / ".join((g or {}).get("needs", [])[:2]),
                "search_keywords": " ".join(x for x in (name if name != "none" else "landscape", r["role"],
                                                        (g["key"][2] if g else ""), shot_size(r["cam"]), r["light"]) if x and x != "-"),
                "generation_prompt": render(r, sec),
                "reason": "THIẾU: không có trong kho" + (f" (kho bị loại: {refused})" if refused else "")})
    renumbered(out, table + sblocks, video_key(video))
    out.write_text(txt_text(table) if table else "", "utf-8")  # one format in both files (label line + one paragraph)
    (out.parent / SEEDANCE_FILE).write_text(txt_text(sblocks) if sblocks else "", "utf-8")  # always written: Seedance or empty
    print(f"{len(table)} prompts in {len(p)} groups -> {out} ({sum(len(r['also']) + 1 for r in table if r['tc_in'])} "
          f"slots covered, {sum(float(r['dur_s'] or 0) for r in table):g} s to generate); "
          f"+ {len(sblocks)} Seedance blocks -> {out.parent / SEEDANCE_FILE} ({sum(float(r['dur_s'] or 0) for r in sblocks):g} s)")
    if missing:
        print("groups without prompts:", missing)


def renumbered(out, table, key):
    """shot_id = the row number (c3v6_9, user 2026-11-10) and the clip's file name: a re-write that moves an ID
    already generated to another slot would place that clip wrong -> stop (--range / new rows go after)."""
    from dvr_cowork.jobs import generated_names
    old = {r["shot_id"]: r.get("tc_in", "") for r in prompt_rows(out.parent)}  # .txt, or the .csv of before
    if not old:
        return
    new = {r["shot_id"]: r["tc_in"] for r in table}
    made = {Path(n).stem for n in generated_names(key).values()}
    moved = sorted(i for i in made & set(old) if new.get(i) != old[i])
    if moved:
        raise SystemExit(f"STOP: {len(moved)} generated clips would change slot ({', '.join(moved[:10])}): keep "
                         f"{out.name} as it is, or ask the user (old clips -> re-place by hand)")


def selftest():
    sl = [{"slot": 1, "status": "THIEU", "dur": 3.0, "need": "[C] Mèo lao", "filter": {"sp": ["golden cat"], "act": ["run"]}},
          {"slot": 2, "status": "THIEU", "dur": 4.0, "need": "[C] Mèo chạy", "filter": {"sp": ["golden cat"], "act": ["run"]}},
          {"slot": 3, "status": "OK", "dur": 2.0, "need": "x", "filter": {}},
          {"slot": 4, "status": "THIEU", "dur": 2.5, "need": "Tán rừng", "filter": {"sp": ["none"], "set": ["canopy"]}}]
    g = groups(sl)
    assert [x["slots"] for x in g] == [[1, 2], [4]] and g[0]["clips"] == 2 and g[1]["key"][0] == "-"
    p = parse_prompts("## G1\naction L>R | long lens | dry savanna | bright daylight\n- A golden cat trots left to right.\n"
                      "action R>L | drone | dry savanna | dusk\n- x\n- y\n## G2\n"
                      "establishing static | drone | canopy | dawn\n- Mist rolls over the canopy.\n")
    assert len(p["G1"]) == 2 and (p["G2"][0]["role"], p["G2"][0]["vec"]) == ("establishing", "static")
    nb = parse_prompts("## G1\naction L>R | long lens | savanna | bright sun, not blown out\n- A young male lion walks off\n")
    assert "young male lion" in NEG.sub("", nb["G1"][0]["text"])  # a field's "not ..." stops at the field end
    assert render(p["G1"][0], 3.2) == (SPEED + ". Wildlife documentary, ultra-photorealistic 4K, 5-second single "
                                       "continuous shot, 16:9, shot on long lens, dry savanna, bright daylight. "
                                       "Natural true-to-life colors like ungraded camera footage: neutral white balance, "
                                       "moderate natural saturation, realistic skin, fur, grass and sky tones. "
                                       "A golden cat trots left to right. " + TAIL), render(p["G1"][0], 3.2)
    assert "6-second" in render(p["G1"][0], 5) and "-second" not in render(p["G1"][0], None)
    four = dict(p["G1"][1], beats=["a", "b", "c", "d"])
    assert "0-2s: a. 2-5s: b. 5-7s: c. 7-10s: d." in render(four, 9), render(four, 9)  # 9 s slot -> 10 s clip
    g1 = {"id": "G1", "key": ("C", "golden cat", "run", "", ""), "clips": 2, "lines": [1], "slots": [1, 2],
          "durs": [2.5, 9.0], "starts": [0, 2.5], "chunks": [[0], [1]]}
    assert slot_of(g1, 1) == ([2], [2.5], 9.0) and slot_of(g1, 2) == ([], [], None)
    # one clip a slot (user 2026-12-17 / 20, every fa_ film): no merge, no contact role asked; 6 s slot -> 7 s clip
    ds = groups([{"slot": k, "line": 1, "status": "THIEU", "start": 7.0 * k, "dur": 7.0, "need": "[C] x",
                  "filter": {"sp": ["golden cat"], "act": ["hunt"]}} for k in (1, 2)])
    assert ds[0]["chunks"] == [[0], [1]] and slot_of(ds[0], 1) == ([2], [14.0], 7.0) and dur_s(6.0) == 7
    row = dict(p["G1"][0], text=p["G1"][0]["text"], cam="wide static tripod", beats=["A golden cat walks, then sniffs"])
    e, w = check({"G1": [row]}, ds)
    assert not e and any("1 prompts for 2 slots" in x for x in w) and not any("contact role" in x for x in w), (e, w)
    assert any("3 prompts for 2 slots" in x for x in check({"G1": [row] * 3}, ds)[0])
    ms = groups([{"slot": 1, "status": "OK", "muse": True, "dur": 4.0, "need": "[C] x", "filter": {"sp": ["golden cat"]}}])
    assert ms and ms[0]["slots"] == [1]  # a WEAK / OK slot plan.py marked for Muse gets its prompt too
    e, _ = check({"G1": [dict(p["G1"][1], text=p["G1"][1]["text"] + " golden cat")]}, [g1])
    assert any("2 beats for a 4 s clip" in x for x in e), e   # prompt 1 sits on the 2.5 s slot: one beat only
    for bad in ("## G1\nCinematic nature documentary, BBC Earth style - x\n",                          # old one-line prompt
                "## G1\naction L>R | Photorealistic wildlife | x | y\n- a\n",                          # header written by hand
                "## G1\naction L>R | lens | x | y\n0-2s: a\n2-10s: b\n",                               # old timed beats
                "## G1\naction L>R | lens | x | y\n",                                                  # clip without a beat
                "## G1\n- a\n"):                                                                       # beat without a clip
        try:
            parse_prompts(bad); raise SystemExit(f"accepted {bad!r}")
        except AssertionError:
            pass
    # coverage: the other character's status in the same sentence
    cov = groups([{"slot": 1, "line": 5, "status": "THIEU", "dur": 3, "need": "[P] heo chạy", "filter": {"sp": ["peccary"], "act": ["run"]}},
                  {"slot": 2, "line": 5, "status": "OK", "dur": 3, "need": "[J] báo lao", "filter": {"sp": ["jaguar"]}}])
    assert cov[0]["lines"] == [5] and cov[0]["others"] == {"J:OK": 1}
    good = ("A single jaguar explodes into a full-speed sprint along a muddy rainforest corridor, running left to right; "
            "distant high-oblique telephoto camera pans hard, no reversing, no snow, no slow motion")
    assert lint("jaguar", "predator_burst", "L>R", good) == []
    bad = [("jaguar", "predator_burst", "L>R", "A single jaguar runs right to left"),           # vector never stated / contradicted
           ("jaguar", "chase", "L>R", good),                                                    # unknown role
           ("jaguar", "predator_burst", "L>R", good + ", then turns around"),                   # reversal
           ("jaguar", "predator_burst", "L>R", good + ", snow on the ground"),                  # biome
           ("sloth", "action", "L>R", "A single sloth sprints left to right along a branch"),   # biology
           ("jaguar", "predator_burst", "L>R", "A single ocelot runs left to right")]           # wrong species
    bad += [("agouti", "action", "L>R", "A single agouti rises onto its hind legs from left to right to listen"),
            ("agouti", "action", "R>L", "A single agouti walks right to left, then remains crouched and motionless right to left")]
    for a in bad:
        assert lint(*a), f"lint passed {a}"
    assert lint("agouti", "action", "L>R", "A single agouti trots left to right, stops short and listens, ears "
                "swivelling") == []  # a direction on the travel verb, the stop without one: fine
    # shared rules (user 2026-12-14): contact fine, gore / rear POV / oversat not; no stare-down, every animal moving
    assert lint("lion", "pounce_contact", "L>R", "A single lion leaps left to right and bites the zebra") == []
    assert any(x.startswith("gore") for x in lint("lion", "action", "L>R", "A single lion leaps left to right, blood on the zebra"))
    assert any(x.startswith("camera") for x in lint("lion", "action", "L>R", "over-shoulder POV behind the lion, it bolts left to right"))
    assert any(x.startswith("color") for x in lint("lion", "action", "L>R", "A single lion bolts left to right, vivid deep gold grass"))
    assert any(x.startswith("stare") for x in lint("lion", "action", "static", "A single lion and a hyena stare at each other"))
    assert any(x.startswith("motion") for x in lint("lion", "action", "static", "A single lion stands still in the grass"))
    assert lint(*good_args) == [] if (good_args := ("jaguar", "predator_burst", "L>R", good)) else 0
    # story truth: a lioness / calf group must name them; no kill unless out=kill; slot refusals summed per group
    tr = {"sex": ["female"], "age": [], "out": []}
    ln = "A single adult lioness crouches low in tall grass, watching left to right"
    assert lint("lion", "action", "L>R", ln, tr) == []
    assert lint("lion", "action", "L>R", ln.replace("adult lioness", "lion"), tr)[0].startswith("truth: sex=female")
    assert any("outcome" in x for x in lint("lion", "action", "L>R", ln + ", then catches a calf", tr))
    assert lint("lion", "action", "L>R", ln + ", then catches a calf", dict(tr, out=["kill"])) == []
    gt = groups([{"slot": 1, "status": "THIEU", "dur": 3, "need": "[L] x", "filter": {"sp": ["lion"], "sex": ["female"]}, "rej": {"sex": 4}},
                 {"slot": 2, "status": "THIEU", "dur": 3, "need": "[L] y", "filter": {"sp": ["lion"]}, "rej": {"sex": 1, "kill": 2}}])
    assert gt[0]["truth"]["sex"] == ["female"] and gt[0]["refused"] == {"sex": 5, "kill": 2}, gt
    clip = lambda t, role="predator_burst": {"role": role, "vec": "L>R", "text": t, "beats": ["it bolts"],  # noqa: E731
                                             "cam": "wide side-on 400mm telephoto"}
    jg = {"id": "G1", "key": ("J", "jaguar", "hunt", "", ""), "clips": 2, "lines": [1], "slots": [1, 2],
          "durs": [4.0, 7.0], "starts": [0, 5], "chunks": [[0], [1]]}
    e, w = check({"G1": [clip(good), clip(good + ".")]}, [jg])
    assert any("near-duplicate" in x for x in e) and not any("pace:" in x for x in e)
    e, w = check({"G1": [clip(good, "pounce_contact"), clip(good + " away", "struggle")]}, [jg])
    assert any("struggle on a 8 s clip" in x for x in e) and not w, (e, w)  # contact clips <= 6 s
    e, _ = check({"G1": [dict(p["G1"][0], text=p["G1"][0]["text"] + " golden cat")]}, [g1])
    assert any("pace:" in x for x in e), e  # "trots" alone: every beat needs a real-speed verb
    # shot size (user 2026-12-14): medium-wide / wide only
    assert all(WIDE.search(c) for c in ("medium-wide 300mm pan", "Wide static", "medium long side tracking",
                                        "elevated oblique aerial / top-down wide"))
    assert not any(WIDE.search(c) for c in ("medium close-up, low angle", "close-up 600mm", "medium shot", "400mm"))
    assert any(x.startswith("size") for x in lint("lion", "action", "L>R", good.replace("jaguar", "lion") + ", close-up of the jaws"))
    assert not any(x.startswith("size") for x in lint("lion", "action", "L>R", good.replace("jaguar", "lion") + ", no close-ups"))
    e, _ = check({"G1": [dict(clip(good), cam="medium close-up, low side angle")]}, [jg])
    assert any("no medium-wide / wide shot size" in x for x in e), e
    print("selftest ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    rng = next((x[8:] for x in sys.argv if x.startswith("--range=")), None)
    if "--selftest" in sys.argv:
        selftest()
    else:
        main(a[0], "write" if "--write" in sys.argv else "check" if "--check" in sys.argv else "list", rng)
