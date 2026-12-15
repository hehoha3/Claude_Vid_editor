"""doc-edit: prompts for the THIẾU slots of plan.json (story 1; --range=A-B inside it), to generate the missing footage.
The intro gets none (user 2026-12-14): real footage + Story 1's Seedance clips (plan.highlights). The Seedance slots
(plan.py carve) are the last blocks of the file, in the Seedance form (seedance.py: listing / blocks_of).

    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py <video>                 # list groups
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py <video> --check         # QC gates + preview
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py <video> --write         # QC, render prompts
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/missing.py --selftest

List mode groups THIẾU slots by character tag + species + action + setting + light and suggests how many
clips to generate, with the story
sentences of the group and the other characters' footage status in them (coverage: a chase whose hunter is
already OK needs only the prey clips). Claude writes .work/doc_edit/<video>/prompts.txt by hand (user 2026-11-02:
Claude, not Gemini; one prompt per slot; story 1 only, so no bank generator) + seedance.txt (seedance.py doc):
    ## G3
    prey_escape L>R | wide side-on 300mm telephoto pan | <place> | bright daylight   <- one clip = prompt k of the group
    - <what happens, English, one beat>                                         <- beats, untimed (the script times them)
    ## +harpy_eagle                           <- extra group (not a THIẾU slot, e.g. daily life): saved to <AI_DIR>/<name>
Prompt k of a group = clip k of the group (bundle, user 2026-12-14: one slot of 3-8 s a clip, adjacent slots of a
line merged; shorter leftovers = a piece of the group's clip in plan.py; 54 clips a video at most); clip length dur_s =
the slot + 1 s, up to the whole second, 4-9 s (2 -> 4, 3.2 -> 5); beats per clip: < 5 s one, < 8 s up to two, else four.
Shot size (user 2026-12-14): medium-wide or wide only, named in the camera field (WIDE); no medium / close-up.
--check / --write run the QC gates (references/missing-prompts.md); --write refuses on errors and writes
<video>/missing-prompt.txt: one block per prompt: label line 'shot_id | tc_in -> tc_out | dur_s s' + the prompt as one paragraph (prompt_rules.txt_text), then the Seedance blocks (label + the form's lines). <video> = the work key, the video folder or its audios folder.
"""
import difflib, json, math, re, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / ".claude" / "skills" / "scan-source" / "scripts"))
from dvr_cowork.config import load_config  # noqa: E402
from dvr_cowork.timecode import parse_clock as secs  # noqa: E402
sys.path.insert(0, str(Path(__file__).parent))
from plan import AGE_CAP, HL_ACT, KILL, SEX_CAP, group_key, spec_meta, tc  # noqa: E402  the story-truth words plan.py checks, same in the prompts
from dvr_cowork.prompt_rules import PROMPT_FILES, SPEED, TAIL, dur_s, prompt_rows, txt_text, issues, paced, render as render_prompt, shot_id, shot_size  # noqa: E402  shared with full-AI
import seedance  # noqa: E402  its blocks close missing-prompt.txt (user 2026-12-14)
# where the user saves generated clips, per plan.json region: amazon = AI root of this machine (config.toml);
# africa = D:\AI_video\_africa\_check (user 2026-10-22; organize.py --africa files them into _africa\<species>)
from dvr_cowork.vtypes import SEEDANCE_SLOT as UNIT, ai_max, check_dir, region_id  # noqa: E402
AI_DIR = {"amazon": load_config()["paths"]["ai_video"], "africa": str(check_dir("africa")),
          "frozen": str(check_dir("frozen"))}  # frozen (was himalaya, user 2026-11-12): D:\AI_video\_frozen\_check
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
NEG = re.compile(r"\b(?:no|not|never|without|avoid)\b[^,.;]*", re.I)  # "no reversing, no snow" are fine
# a direction glued to a non-travel verb ("rises left to right", "motionless right to left"): written to pass the
# vector gate, it makes the generator slide a still animal (Gemini draft 2026-11-01); still animal = vector static.
# Gaze is fine ("crouches, watching left to right": eyeline), so look / watch / face / turn are not in the list, and
# the direction must sit in the same clause (no comma between)
STILL_DIR = re.compile(r"\b(?:rises?|rising|crouch\w*|rest\w*|motionless|remains?|stays?|reach\w*|lowers?|lowering|"
                       r"settles?|settling|sits?|sitting|freez\w*|frozen|stands? still|pauses?|listen\w*|lifts?|lifting)\b"
                       r"[^.,;]{0,30}?\b(?:from )?(?:left to right|right to left|away to (?:the )?upper (?:right|left))")
DUP = 0.9  # two prompts of one group this similar = the same shot twice
# generator quota (user 2026-12-14, Seedance's rule): one clip = one slot of UNIT 3-8 s (adjacent THIẾU slots of one
# line merged), clip = dur_s 4-9 s; a shorter leftover slot gets no prompt of its own: plan.py fills it with a piece of
# a generated clip of its group (GEN_REUSE). At most MAX_PROMPTS clips a video (hard cap 54, user 2026-12-13; never
# asked); the slots left out stay THIẾU and are filled from the library by after-gen-vid / fill-THIEU (--sub-broad)
MAX_PROMPTS = 54
STRONG_ACT = HL_ACT - {"run"}  # user 2026-11-30: a strong shot = chase / fight / pounce / attack, the dramatic ones
# user 2026-12-14: medium-wide (trung-xa) and wide (xa) only; never medium, medium close-up, close-up (trung, trung-cận, cận)
WIDE = re.compile(r"\b(?:extreme wide|very wide|wide|establishing|medium[- ](?:wide|long))\b", re.I)
CLOSE = re.compile(r"\b(?:(?:extreme |medium[- ])?close[- ]?ups?|close shot|close framing|tight(?:ly)? fram\w*|macro|"
                   r"medium shot|mid[- ]shot|detail shot|fills? the frame)\b", re.I)


def bundle(gs, slots, cap=MAX_PROMPTS, s2=math.inf):
    """g["chunks"] = index lists into g["slots"]: runs of adjacent slots of one line (each starts where the one before
    ends) packed to <= UNIT[1] s; a run of >= UNIT[0] s is one clip (a slot > 8 s alone), a shorter one goes to
    g["reuse"] (plan.py: a piece of the group's clip), except in a group with no such run: its longest run is the clip.
    The first `cap` clips by: story-1 strong shots, story 1, strong shots after it, the earliest; s2 = start of
    story 2. -> slots left without a prompt (reuse ones included)."""
    info = {s["slot"]: s for s in slots}
    allc = []
    for g in gs:
        runs, cur = [], []  # strong groups (contact): slots <= CONTACT_MAX - 1 s (user 2026-12-14)
        hi = min(UNIT[1], CONTACT_MAX - 1) if g["key"][2] in STRONG_ACT else UNIT[1]
        for i, d in enumerate(g["durs"]):
            p = info[g["slots"][cur[-1]]] if cur else None
            s = info[g["slots"][i]]
            if not (p and p.get("line") == s.get("line") and abs(p.get("start", 0) + p["dur"] - s.get("start", 0)) < 0.05
                    and sum(g["durs"][j] for j in cur) + d <= hi + 1e-6):
                if cur:
                    runs.append(cur)
                cur = []
            cur.append(i)
        if cur:
            runs.append(cur)
        sec = lambda r: sum(g["durs"][j] for j in r)  # noqa: E731
        keep = [r for r in runs if sec(r) >= UNIT[0] - 1e-6] or [max(runs, key=sec)]
        g["reuse"] = [i for r in runs if r not in keep for i in r]
        allc += [(g, r) for r in keep]

    def prio(gc):
        ss = [info[gc[0]["slots"][i]] for i in gc[1]]
        s1 = any(s.get("start", 0) < s2 for s in ss)
        hit = any(set(s["filter"].get("act") or []) & STRONG_ACT for s in ss)
        tier = 0 if s1 and hit else 1 if s1 else 2 if hit else 3
        return tier, min(s.get("start", 0) for s in ss)
    kept = {id(c) for _, c in sorted(allc, key=prio)[:cap]}
    for g in gs:
        g["chunks"] = [c for gg, c in allc if gg is g and id(c) in kept]
        g["clips"] = len(g["chunks"])
    return sum(len(c) for _, c in allc if id(c) not in kept) + sum(len(g["reuse"]) for g in gs)


def groups(slots, status="THIEU", pre="G"):
    g = defaultdict(list)
    for s in slots:
        if s["status"] != status or s.get("seedance"):  # Seedance slots: their own blocks (seedance.blocks_of)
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
                    # one prompt per THIẾU slot (user 2026-10-17: half the clips of a round fail tagging, so fewer
                    # clips left slots empty)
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
    return errs + issues(text)  # shared with 8p: no gore / stare-down / slow-mo / rear POV / oversat, animals moving


def slot_of(g, k):
    """Prompt k (0-based) of group g -> (slots, starts, timeline s) of its chunk: one clip cut into those slots in
    time order (bundle). No chunk (an extra): ([], [], None)."""
    c = (g.get("chunks") or [])[k] if g and k < len(g.get("chunks") or []) else None
    if c is None:
        return [], [], None
    return [g["slots"][i] for i in c], [g["starts"][i] for i in c], round(sum(g["durs"][i] for i in c), 2)


def max_beats(seconds):
    return 4 if seconds is None else next(n for lim, n in MAX_BEATS if dur_s(seconds) < lim)


def check(p, gs):
    """QC every clip of prompts.txt; returns (errors, warnings)."""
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
        if g and g["key"][2] in ("fight", "attack", "hunt", "catch") and not any(r["role"] in CONTACT_ROLES for r in rows):
            warns.append(f"{gid}: a {g['key'][2]} group without a contact role ({', '.join(sorted(CONTACT_ROLES))})")
        for a in range(len(rows)):
            for b in range(a + 1, len(rows)):
                if difflib.SequenceMatcher(None, rows[a]["text"], rows[b]["text"]).ratio() >= DUP:
                    errs.append(f"{gid}#{a + 1} and #{b + 1}: near-duplicate prompts, give each a distinct role/framing")
        if g and len(rows) > g["clips"]:
            errs.append(f"{gid}: {len(rows)} prompts for {g['clips']} clips (budget, cap {MAX_PROMPTS} a video)")
        if sum(r["role"] == "relationship_wide" for r in rows) > 1:
            warns.append(f"{gid}: more than one two-species relationship_wide clip")
    if (n := sum(map(len, p.values()))) > MAX_PROMPTS:
        errs.append(f"{n} prompts: cap {MAX_PROMPTS} a video")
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
            clip["text"] = " ".join([clip["cam"], clip["place"], clip["light"]] + clip["beats"])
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
    AI, BAD_ENV = AI_DIR[region], BAD_ENV_REGION.get(region, BAD_ENV)
    ss = [s for s in slots if s.get("seedance")]  # plan.py carve: story 1's strong action
    slots = [s for s in slots if s.get("open_ok", True) and not s.get("intro")]  # story 1 (plan.py open_ok); after story 1 plan.py
    if rng:  # fills the body with footage (BODY_SUB). --range=0:00-6:30: only THIẾU slots starting inside it
        a, b = (secs(x) for x in rng.split("-"))
        slots = [s for s in slots if a <= s.get("start", 0) < b]
    gs = groups(slots)  # THIẾU only (user 2026-11-05: no WEAK prompts)
    spec = work / "spec.txt"  # story 2 start: story 1 comes first in bundle()
    meta = spec_meta(spec.read_text("utf-8"), plan.get("end"), plan["intro"]) if spec.exists() else {"stories": []}
    s2 = next((t for k, t in meta["stories"] if k == 2), math.inf)
    left = bundle(gs, slots, s2=s2)
    at = {s["slot"]: s.get("start", 0) for s in slots}
    if mode == "list":
        print(f"{sum(len(g['slots']) for g in gs)} THIEU slots, {sum(g['sec'] for g in gs):.0f}s -> "
              f"{len(gs)} groups, {sum(g['clips'] for g in gs)} clips (cap {MAX_PROMPTS}, "
              f"one slot {UNIT[0]:g}-{UNIT[1]:g} s a clip, clip {dur_s(0):g}-{dur_s(UNIT[1]):g} s, story 2 at {tc(s2) if s2 < math.inf else '-'}, "
              f"one prompt per clip); {left} slots without a prompt -> a piece of their group's clip, else library "
              f"at after-gen-vid / fill-THIEU"
              + ("" if rng else " (story 1; the intro: real footage + Seedance)"))
        for g in gs:
            tag, sp, act, st, li = g["key"]
            print(f"{g['id']} [{tag}] sp={sp} act={act or '-'} set={st or '-'} light={li or '-'} | "
                  f"{len(g['slots'])} slots {g['sec']}s -> {g['clips']} clips | ## {','.join(map(str, g['lines']))} | "
                  f"others there: {g['others'] or '-'} | "
                  + "truth " + (" ".join(f"{t}={','.join(v)}" for t, v in g["truth"].items() if v) or "-")
                  + (f" | refused in library: {g['refused']}" if g["refused"] else "") + " | " + " / ".join(g["needs"][:4]))
            # clip k = prompt k: its slots joined by '+' (one beat per slot reads best), each slot its own part
            print("   clips " + (" ".join("+".join(f"{tc(at[g['slots'][i]])}({g['durs'][i]:g}s)" for i in c)
                                          for c in g["chunks"]) or "none (cap): library")
                  + (" | reuse " + " ".join(f"{tc(at[g['slots'][i]])}({g['durs'][i]:g}s)" for i in g["reuse"]) if g["reuse"] else ""))
        print("\n".join(seedance.listing(ss, work)) if ss else "Seedance: no slot (fa_ story 1 strong action, plan.py)")
        return
    p = parse_prompts((work / "prompts.txt").read_text("utf-8"))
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
    out.write_text(txt_text(table + sblocks), "utf-8")  # 54 prompts, then the Seedance ones: one format (label line + one paragraph)
    print(f"{len(table)} prompts in {len(p)} groups -> {out} ({sum(len(r['also']) + 1 for r in table if r['tc_in'])} "
          f"slots covered, {sum(float(r['dur_s'] or 0) for r in table):g} s to generate; {left} slots left to the library); "
          f"+ {len(sblocks)} Seedance blocks at the end")
    for g in gs:
        if g["id"] in p:
            sp = g["key"][1]
            name = "landscape" if sp == "none" else sp.split(",")[0].replace(" ", "_")
            # africa: flat into _africa\_check, organize.py --africa files them into _africa\<species> after tagging
            print(f"  {g['id']} {len(p[g['id']])} clips -> " + (f"{AI} (species {name})" if region == "africa" else f"{AI}\\{name}"))
    for k in extra:
        print(f"  {k} {len(p[k])} clips -> {AI}\\{k[1:]}")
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
    # bundle (user 2026-12-14): one slot of 3-8 s a clip; hard cap (user 2026-11-30): story-1 chase / fight first
    cat = {"need": "[C] x", "status": "THIEU", "filter": {"sp": ["golden cat"], "act": ["run"]}}
    bs = [dict(cat, slot=k, dur=d, start=t) for k, d, t in ((1, 3, 0), (2, 3, 10), (3, 3, 20), (4, 6.5, 30))]
    bs[2]["rej"], bs[3]["filter"] = {"sex": 2}, {"sp": ["golden cat"], "act": ["chase"]}
    bg = groups(bs)  # G1 run (slots 1-3), G2 chase (slot 4)
    assert bundle(bg, bs, cap=9) == 0 and bg[0]["chunks"] == [[0], [1], [2]] and bg[1]["chunks"] == [[0]]
    assert bundle(bg, bs, cap=2) == 2 and bg[0]["chunks"] == [[0]] and bg[1]["chunks"] == [[0]]  # chase > refused
    assert slot_of(bg[0], 0) == ([1], [0], 3) and bg[0]["clips"] == 1
    assert bundle(bg, bs, cap=2, s2=25) == 2 and bg[0]["chunks"] == [[0], [1]]  # story 1 before story-2 chase
    assert bundle(bg, bs, cap=1) == 3 and bg[0]["chunks"] == [] and bg[1]["chunks"] == [[0]]  # never over the cap: the chase
    # adjacent slots of one line merge into one 3-8 s slot; a shorter leftover = reuse; a group of only short slots
    # keeps its longest run as the clip
    ad = [dict(cat, slot=k, dur=d, start=t, line=ln) for k, d, t, ln in
          ((1, 1.5, 0, 5), (2, 2, 1.5, 5), (3, 1.2, 40, 6), (4, 5, 50, 7), (5, 4, 55, 7))]
    ad.append(dict(cat, slot=6, dur=2, start=80, line=8, filter={"sp": ["tapir"]}))
    ag = groups(ad)
    assert bundle(ag, ad) == 1 and ag[0]["chunks"] == [[0, 1], [3], [4]] and ag[0]["reuse"] == [2], ag
    assert ag[1]["chunks"] == [[0]] and ag[1]["reuse"] == [], ag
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
    assert any("without a contact role" in x for x in w), w  # a hunt group: >= 1 contact role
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
