"""doc-edit Seedance (user 2026-12-13): Seedance 2.5 Flash clips on the earliest strong-action shots of story 1 of a
fa_ film, exactly SEEDANCE_S (66) s of generated clip a film. Its prompts are the last blocks of missing-prompt.txt
(user 2026-12-14), in the Seedance form; missing.py lists, QCs and writes them with the other prompts.

    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/seedance.py gen <video> [--retry ID]  # generate -> <video>/shots/<id>.mp4
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/seedance.py --selftest

plan.py (carve): story 1 (intro end -> story 2), runs of consecutive slots of one line whose act is strong (ACTS:
run / chase / fight / pounce (catch) / stalk...) -> units of SEEDANCE_SLOT 3-8 s, earliest first, clip =
ceil(slot + 1) = 4-9 s, until the clips sum to 66 s (seconds left go to the handles, a clip <= 9 s). The slot gets
pin=none (THIẾU for footage, no Veo / Kling prompt) and s["seedance"] = {id: cNvK_seedanceH, clip: N}. The intro
never gets a Seedance slot: it previews these clips (plan.highlights).
Style 2 (docs, fa2; user 2026-12-16): the clips go to the INTRO instead (carve_intro, after the footage match): first
the shots the beats mark `ai` (a disaster landscape, an emotion the library cannot show; the 0:00 opener may be one),
then the intro shots no library clip fits (THIẾU), then the ones it only half fits (WEAK). Clip = slot + 1 s, no top-up: seconds not needed are saved. A slot
whose clip is paid for keeps its id on every re-plan (keep_intro).
Claude writes .work/doc_edit/<video>/seedance.txt, per id the creative fields only (the form's fixed lines come
from here: input/Prompt Form Hyper-Realistic Animal Documentary Seedance Prompt.md); medium-wide / wide only:
    ## c4v3_seedance1
    Subject: a lean lioness with a scarred left ear, in dry golden savanna grassland
    Action: one action, start -> end
    Micro: shoulder muscles rippling, ears rotating, tail tip flicking
    Env: dry grass bending and springing back, dust drifting
    Light: bright harsh midday sun, short hard shadows
    Sound: wind through dry grass, distant impala calls
The user may edit missing-prompt.txt; gen sends its text (paused: only on the user's word). Never two charges for one
shot: its submit_id is saved in seedance_jobs.json BEFORE the call; a rerun only waits / downloads; a failed shot is
sent again only with --retry <id>. A clip lands in shots/ only after ffprobe.
"""
import hashlib, json, math, os, re, shutil, subprocess, sys, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from dvr_cowork.prompt_rules import NEG, SPEED, dur_s, prompt_file, prompt_rows, shot_id  # noqa: E402
from dvr_cowork.vtypes import SEEDANCE_S, SEEDANCE_SLOT  # noqa: E402

CLIP_MAX = dur_s(SEEDANCE_SLOT[1])  # 9 s
MODEL, MODE, RATIO, RES = "seedance_2.5_flash", "t2v", "16:9", "720p"
EXE = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "bin" / "dreamina-canvas.exe"
FIELDS = ("Subject", "Action", "Micro", "Env", "Light", "Sound")
STYLE = "Wildlife documentary, real camera footage."  # user 2026-12-15: no BBC / NatGeo words (prompt_rules.SLOWMO)
LENS = {  # act -> (Shot on ..., Camera behavior ...), the form's examples 1, 3, 4
    "chase": ("a 500mm telephoto lens on a vehicle-mounted gyro-stabilized gimbal, tracking parallel to the action at "
              "ground level, wide framing with the whole bodies and the ground ahead in frame, shallow depth of field, "
              "the background streaking past",
              "fast lateral tracking at the animals' running speed, slight natural judder from the moving vehicle, "
              "motion blur on the legs while the torso stays sharp, a quick re-focus snap as the gap closes"),
    "fight": ("a 600mm telephoto lens on a fixed tripod inside a camouflaged hide, medium-wide framing that keeps both "
              "animals in frame, shallow depth of field",
              "the lens struggling slightly to keep both animals in frame, quick re-centering when they break apart, "
              "subtle judder from the heavy lens, a soft focus pull as they move closer"),
    "stalk": ("a 700mm telephoto lens on a fixed tripod inside a camouflaged ground hide, medium-wide framing with the "
              "whole body in frame, shallow depth of field, soft natural bokeh background",
              "slow near-imperceptible pan tracking the subject, subtle micro-shake from the heavy telephoto lens, a fast "
              "reframe when it bursts forward, a soft focus pull as it moves"),
}
LAND = ("a wide cinema zoom on a fixed heavy tripod from a safe distant ridge, wide framing with the whole scale of the "
        "terrain in frame, deep focus, the sky and the ground both readable",
        "a locked-off frame with slight natural wind shake, a small corrective pan as the event grows")  # sp=none: no animal
ACT_LENS = {"run": "chase", "chase": "chase", "charge": "chase", "hunt": "chase", "fight": "fight", "attack": "fight",
            "catch": "fight"}  # else stalk
# user 2026-12-14: Seedance takes story 1's strong action: runs, chases, fights, pounces (catch), stalking
# the owner of the strong-action words: plan.HL_ACT = ACTS - stalk, plan.OPEN_ACT = ACTS - charge
ACTS = {"run", "chase", "charge", "hunt", "fight", "attack", "catch", "jump", "stalk"}
ACT_POWER = {"catch": 2, "fight": 2, "attack": 2, "charge": 2, "hunt": 1, "chase": 1, "jump": 1}  # else 0 (run, stalk)
CONT = ("single continuous take, no cuts, no on-screen text or graphics, no logos, no watermark, no drone orbit, "
        "no dramatic camera moves, no slow motion, no blood, no gore")
ASKS = re.compile(r"\b(?:\d+(?:\.\d+)?\s*(?:s|sec|secs|seconds?)\b|drone orbit|music|score|narration|voice-?over|"
                  r"slow[- ]motion|text overlay|title card)", re.I)


def tc(s):
    return f"{int(s // 60):02d}:{s % 60:04.1f}"


def is_id(name):
    """A Seedance shot_id / shots/ file stem: c4v3_seedance2 (or seedance2 outside a channel)."""
    return bool(re.search(r"(?:^|_)seedance\d+$", name))


# ------------------------------------------------------------------ plan.py: reserve the slots
def units_of(run):
    """Consecutive whole slots of one strong run -> lists of slots totalling 3-8 s; a slot > 8 s alone (split later)."""
    lo, hi = SEEDANCE_SLOT
    out, cur = [], []
    for s in run:
        if s["dur"] > hi:
            if cur and sum(x["dur"] for x in cur) >= lo:
                out.append(cur)
            out.append([s]); cur = []
            continue
        if cur and sum(x["dur"] for x in cur) + s["dur"] > hi:
            if sum(x["dur"] for x in cur) >= lo:
                out.append(cur)
            cur = []
        cur.append(s)
    if cur and sum(x["dur"] for x in cur) >= lo:
        out.append(cur)
    return out  # a tail < 3 s stays footage


def carve(slots, s1, s2, video):
    """Reserve the Seedance slots in place (see module doc) -> one summary line."""
    lo, hi = SEEDANCE_SLOT
    strong = lambda s: (s["src"] != "GFX" and not s.get("opener") and s1 - 1e-6 <= s["start"]  # noqa: E731
                        and s["start"] + s["dur"] <= s2 + 1e-6 and set(s["filter"].get("act") or []) & ACTS
                        and "pin" not in s["filter"])
    runs, cur = [], []
    for s in slots:
        if strong(s) and cur and cur[-1]["line"] == s["line"]:
            cur.append(s)
        else:
            if cur:
                runs.append(cur)
            cur = [s] if strong(s) else []
    if cur:
        runs.append(cur)
    total, pick = 0, []
    # user 2026-12-15: strongest acts first (contact / fight), then earliest; plain run / stalk only fill the rest
    power = lambda u: max(ACT_POWER.get(a, 0) for x in u for a in x["filter"].get("act") or [])  # noqa: E731
    for u in sorted((u for r in runs for u in units_of(r)), key=lambda u: (-power(u), u[0]["start"])):
        d = sum(x["dur"] for x in u)
        k = math.ceil(d / hi - 1e-9)
        clips = [dur_s(d / k)] * k
        if total + sum(clips) <= SEEDANCE_S:
            pick.append((u, k, clips)); total += sum(clips)
    pick.sort(key=lambda p: p[0][0]["start"])  # shot ids + handles stay chronological
    for _, _, clips in pick:  # leftover -> handles, earliest first
        for j, c in enumerate(clips):
            add = min(CLIP_MAX - c, SEEDANCE_S - total)
            clips[j] += add; total += add
    new, h, first = {}, 0, None
    for u, k, clips in pick:
        d = sum(x["dur"] for x in u)
        a = u[0]
        audio = [e for x in u for e in x.get("audio", [])]
        parts = []
        for j in range(k):
            h += 1
            p = {kk: v for kk, v in a.items() if kk != "chain"}
            p.update(start=round(a["start"] + j * d / k, 2), dur=round(d / k, 2), src="ai",
                     filter={**a["filter"], "pin": ["none"]}, audio=audio if j == 0 else [],
                     seedance={"id": shot_id(video, f"seedance{h}"), "clip": clips[j]})
            parts.append(p)
        first = first if first is not None else a["start"]
        new[id(a)] = parts
        for x in u[1:]:
            new[id(x)] = []
    slots[:] = [p for s in slots for p in new.get(id(s), [s])]
    for i, s in enumerate(slots, 1):
        s["slot"] = i
    if not pick:
        return "seedance: none (no strong action of 3+ s in story 1)"
    last = max(p["start"] + p["dur"] for u, _, _ in pick for p in u)
    return (f"seedance: {h} shots, {total} s of {SEEDANCE_S} s ({tc(first)} -> {tc(last)})"
            + ("" if total == SEEDANCE_S else " - story 1 has no more strong action"))


def paid(work, vdir):
    """Seedance ids that are on disk or sent to the generator (seedance_jobs.json, not failed): never moved."""
    jp = Path(work) / "seedance_jobs.json"
    jobs = json.loads(jp.read_text("utf-8")).get("shots", {}) if jp.exists() else {}
    return {p.stem for p in (Path(vdir) / "shots").glob("*seedance*.mp4") if is_id(p.stem)} | \
        {i for i, j in jobs.items() if j.get("state") != "failed"}


def reserve(s, sid, clip):
    s.update(src="ai", filter={**s["filter"], "pin": ["none"]}, seedance={"id": sid, "clip": clip})


def keep_intro(slots, old, done, every=False):
    """Style 2, before the match: the last plan's intro Seedance slots keep their id when the clip is paid for (done)
    or `every` (after-gen-vid / fill-THIEU: nothing new is asked). -> ids of `done` that lost their slot."""
    lost = []
    for p in old:
        g = p.get("seedance")
        if not g or not p.get("intro") or not (every or g["id"] in done):
            continue
        s = next((s for s in slots if s.get("intro") and not s.get("seedance") and s["line"] == p["line"]
                  and abs(s["start"] - p["start"]) < 0.5 and s["dur"] <= g["clip"]), None)
        if s:
            reserve(s, g["id"], g["clip"])
        elif g["id"] in done:
            lost.append(g["id"])
    return lost


def carve_intro(slots, video):
    """Style 2, after the match: Seedance for the intro slots marked `ai` (s["ask"]), then for the THIẾU ones, then the WEAK
    ones (user: use the 66 s in the intro), each group in time order, while the clips fit in SEEDANCE_S. A slot over SEEDANCE_SLOT's max is left out and named."""
    intro = [s for s in slots if s.get("intro") and s["src"] != "GFX"]
    kept = [s for s in intro if s.get("seedance")]
    total, used = sum(s["seedance"]["clip"] for s in kept), {s["seedance"]["id"] for s in kept}
    pick, long_, over = [], [], []
    for s in sorted((s for s in intro if not s.get("seedance") and (s.get("ask") or s.get("status") in ("THIEU", "WEAK"))),
                    key=lambda s: (0 if s.get("ask") else 1 if s.get("status") == "THIEU" else 2, s["start"])):
        c = dur_s(s["dur"])
        if s["dur"] > SEEDANCE_SLOT[1] + 0.05:
            long_.append(s)
        elif total + c > SEEDANCE_S:
            over.append(s)
        else:
            pick.append((s, c)); total += c
    weak = sum(not s.get("ask") and s.get("status") == "WEAK" for s, _ in pick)
    h = 0
    for s, c in sorted(pick, key=lambda x: x[0]["start"]):
        while (sid := shot_id(video, f"seedance{(h := h + 1)}")) in used:
            pass
        reserve(s, sid, c)
        s["status"] = "THIEU"
    at = lambda ss: ", ".join(tc(s["start"]) for s in ss)  # noqa: E731
    n = len(kept) + len(pick)
    return (f"seedance intro: {n} shots, {total} s of {SEEDANCE_S} s" + (f" ({SEEDANCE_S - total} s saved)" if total < SEEDANCE_S else "")
            + f"; {sum(bool(s.get('ask')) for s, _ in pick)} asked, {sum(not s.get('ask') for s, _ in pick) - weak} not in the library, {weak} WEAK, {len(kept)} kept"
            + (f"; over {SEEDANCE_SLOT[1]:g} s, split the line: {at(long_)}" if long_ else "")
            + (f"; no seconds left (library at after-gen-vid): {at(over)}" if over else ""))


# ------------------------------------------------------------------ missing.py: list / QC / blocks
def listing(ss, work):
    """Lines of missing.py's list: the Seedance slots (id, tc, clip s, story truth, line) + those not written yet."""
    have = parse_fields((work / "seedance.txt").read_text("utf-8")) if (work / "seedance.txt").exists() else {}
    out = [f"Seedance: {len(ss)} slots, {sum(s['seedance']['clip'] for s in ss)} s -> write {work / 'seedance.txt'} "
           "(per id: Subject / Action / Micro / Env / Light / Sound, one line each; the last blocks of missing-prompt.txt)"]
    for s in ss:
        f = s["filter"]
        truth = " ".join(f"{k}={','.join(f[k])}" for k in ("sex", "age", "out", "light", "set") if f.get(k))
        out.append(f"{s['seedance']['id']} | {tc(s['start'])} -> {tc(s['start'] + s['dur'])} | {s['seedance']['clip']} s | "
                   f"sp={','.join(f.get('sp', []))} act={','.join(f.get('act', []))} {truth} | ## {s['line']} {s['need']}")
    if miss := [s["seedance"]["id"] for s in ss if s["seedance"]["id"] not in have]:
        out.append("not written yet: " + ", ".join(miss))
    return out


def parse_fields(text):
    out, cur = {}, None
    for line in text.splitlines():
        if m := re.match(r"##\s*(\S+)", line):
            cur = out.setdefault(m[1], {})
        elif cur is not None and (m := re.match(r"(\w+)\s*:\s*(.+)", line.strip())):
            cur[m[1].capitalize()] = m[2].strip().rstrip(".")
    return out


def render(s, f):
    act = next((ACT_LENS[a] for a in s["filter"].get("act", []) if a in ACT_LENS), "stalk")
    lens, cam = LENS[act] if s["filter"].get("sp", ["none"]) != ["none"] else LAND
    return " ".join([f"{SPEED}.", STYLE, f"Shot on {lens}.", f"Subject: {f['Subject']}.", f"Action: {f['Action']}.",
                      f"Micro-movements: {f['Micro']}.", f"Camera behavior: {cam}.",
                      f"Environmental response: {f['Env']}.", f"Lighting: {f['Light']}, natural exposure, no color grading.",
                      f"Sound: {f['Sound']}, no score, no narration.", f"Continuity: {CONT}."])


def qc(s, f, lint):
    """Problems of one shot's fields (missing.lint gates without the vector one; lint is passed in: missing imports us)."""
    errs = [f"field {k} missing" for k in FIELDS if not f.get(k)]
    text = " ".join(f.get(k, "") for k in FIELDS)
    errs += [f"ask: '{m[0]}' (length is the platform's control; no music / narration / slow motion)"
             for m in ASKS.finditer(NEG.sub("", text))]
    truth = {k: s["filter"].get(k, []) for k in ("sex", "age", "out")}
    errs += [e for e in lint(",".join(s["filter"].get("sp", ["none"])), "-", "-", text, truth)
             if not e.startswith("vector:")]
    return errs


def blocks_of(ss, work, vdir, lint):
    """QC seedance.txt against the plan's Seedance slots -> (errors, [{shot_id, tc_in, tc_out, dur_s, generation_prompt}]: the form's
    fields as one paragraph, missing.py writes them last in missing-prompt.txt)."""
    if not ss:
        return [], []
    p = work / "seedance.txt"
    fields = parse_fields(p.read_text("utf-8")) if p.exists() else {}
    ids = [s["seedance"]["id"] for s in ss]
    errs = [f"{i}: not a Seedance slot of the plan" for i in fields if i not in ids]
    errs += [f"{i}: not written (seedance.txt)" for i in ids if i not in fields]
    errs += [f"{s['seedance']['id']}: {e}" for s in ss if s["seedance"]["id"] in fields
             for e in qc(s, fields[s["seedance"]["id"]], lint)]
    done = {p.stem for p in (Path(vdir) / "shots").glob("*seedance*.mp4") if is_id(p.stem)}
    errs += [f"{i}: already generated but no longer a Seedance slot (re-plan moved it)" for i in done if i not in ids]
    return errs, [{"shot_id": s["seedance"]["id"], "tc_in": tc(s["start"]), "tc_out": tc(s["start"] + s["dur"]),
                   "dur_s": s["seedance"]["clip"], "generation_prompt": render(s, fields[s["seedance"]["id"]])}
                  for s in ss if s["seedance"]["id"] in fields]  # rows like missing.py's table: txt_text writes both


# ------------------------------------------------------------------ gen
def blocks(vdir):
    """The Seedance blocks of missing-prompt.txt -> [(id, clip s, prompt)]."""
    return [(r["shot_id"], int(float(r["dur_s"] or 0)), r["generation_prompt"]) for r in prompt_rows(vdir)
            if is_id(r["shot_id"])]


def cli(*args, timeout=None):
    r = subprocess.run([str(EXE), *args, "--format", "json"], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    try:
        return json.loads(r.stdout or r.stderr)
    except ValueError:
        return {"ok": False, "error": {"message": (r.stderr or r.stdout or f"exit {r.returncode}").strip()[-300:]}}


def save(path, jobs):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(jobs, indent=1), "utf-8")
    tmp.replace(path)


def err(r):
    e = r.get("error") or {}
    return f"{e.get('code', '')} {e.get('reason', '')} {e.get('message', '')}".strip()[:200]


FAIL = re.compile(r"fail|cancel|reject|error|expired", re.I)


def run_gen(vdir, work, plan_ids, retry=None, probe=None):
    """plan_ids = {id: clip s} of plan.json. -> summary line. Every state change is saved before the next call."""
    rows = blocks(vdir)
    got = {i: d for i, d, _ in rows}
    bad = [f"{i}: {got.get(i)} s in the file, {d} s in the plan" for i, d in plan_ids.items() if got.get(i) != d]
    bad += [f"{i}: not a Seedance slot of the plan" for i in got if i not in plan_ids]
    if sum(plan_ids.values()) > SEEDANCE_S:
        bad.append(f"plan holds {sum(plan_ids.values())} s > {SEEDANCE_S} s")
    if bad:
        raise SystemExit("STOP (missing.py --write again, or re-plan):\n" + "\n".join(bad))
    jp = work / "seedance_jobs.json"
    jobs = json.loads(jp.read_text("utf-8")) if jp.exists() else {"shots": {}}
    if not jobs.get("project_id"):
        r = cli("canvas", "create", vdir.name, "--non-interactive")
        if not r.get("ok"):
            raise SystemExit(f"STOP: canvas create: {err(r)} (auth: dreamina-canvas auth login)")
        jobs.update(project_id=r["data"]["project"]["projectId"], url=r["data"]["project"].get("webUrl", ""))
        save(jp, jobs)
    pid, shots, notes = jobs["project_id"], vdir / "shots", []
    shots.mkdir(exist_ok=True)
    for sid, dur, prompt in rows:  # 1) submit what has no submission yet
        j, sha = jobs["shots"].get(sid), hashlib.sha256(prompt.encode()).hexdigest()[:12]
        if (shots / f"{sid}.mp4").exists():
            continue
        if j and sid == retry and j["state"] in ("failed", "submitted", "done"):
            j = None  # the user's --retry: a new submission (charged again)
        if j and j["sha"] != sha and j["state"] != "pending":
            notes.append(f"{sid}: prompt edited after submit (kept the first; --retry {sid} to regenerate)")
        if j and j["state"] != "pending":
            continue
        if j and cli("operation", "wait", j["submit_id"], "--project-id", pid, "--timeout", "0").get("ok"):
            j["state"] = "submitted"; save(jp, jobs)  # the earlier call did submit
            continue
        j = j or {"submit_id": str(uuid.uuid4()), "sha": sha}
        j["state"] = "pending"; jobs["shots"][sid] = j; save(jp, jobs)  # saved BEFORE the call: never a 2nd charge
        # ponytail: Dreamina refuses --yes without credit approval; use --credit-ceiling <N> instead before un-pausing gen
        r = cli("node", "create", "video", "--project-id", pid, "--mode", MODE, "--model", MODEL, "--ratio", RATIO,
                "--resolution", RES, "--duration", str(dur), "--count", "1", "--prompt", prompt, "--title", sid,
                "--run", "--yes", "--non-interactive", "--submit-id", j["submit_id"])
        if r.get("ok"):
            j.update(state="submitted", node_id=((r.get("data") or {}).get("node") or {}).get("nodeId", ""))
        else:
            notes.append(f"{sid}: submit {err(r)} (kept pending; gen again resumes with the same submit id)")
        save(jp, jobs)
    for sid, dur, _ in rows:  # 2) wait + download
        j = jobs["shots"].get(sid)
        if (shots / f"{sid}.mp4").exists():
            if j:
                j["state"] = "done"
            continue
        if not j or j["state"] != "submitted":
            continue
        r = cli("operation", "wait", j["submit_id"], "--project-id", pid, "--timeout", "30m", timeout=1900)
        d = r.get("data") or {}
        res = [x for x in d.get("resources") or [] if x.get("resourceId") and not FAIL.search(x.get("state", ""))]
        if not r.get("ok") or not res:
            if FAIL.search(f"{d.get('state', '')} {err(r)}"):
                j.update(state="failed", error=(err(r) or d.get("state", ""))[:200])
                notes.append(f"{sid}: failed ({j['error']}); --retry {sid} sends it again (charged)")
            else:
                notes.append(f"{sid}: still generating ({err(r) or d.get('state')}); gen again only waits")
            save(jp, jobs)
            continue
        tmp = work / "seedance_dl" / f"{sid}.mp4"
        tmp.parent.mkdir(exist_ok=True)
        r = cli("resource", "download", res[0]["resourceId"], "--project-id", pid, "--output", str(tmp))
        try:
            if not r.get("ok"):
                raise RuntimeError(err(r))
            got_s = (probe or _probe)(tmp)
            if got_s < dur - 1.5:
                notes.append(f"{sid}: {got_s:.1f} s, asked {dur} s (kept; check it)")
            shutil.move(str(tmp), str(shots / f"{sid}.mp4"))
            j.update(state="done", resource_id=res[0]["resourceId"])
        except Exception as e:  # noqa: BLE001  generation is paid: only the download is redone next run
            notes.append(f"{sid}: download {str(e)[:120]} (gen again downloads, no new charge)")
            j["resource_id"] = res[0]["resourceId"]
        save(jp, jobs)
    st = [jobs["shots"].get(i, {}).get("state", "new") for i, _, _ in rows]
    done = sum((shots / f"{i}.mp4").exists() for i, _, _ in rows)
    print(f"seedance {vdir.name}: {done}/{len(rows)} in shots ({sum(got.values())} s), {st.count('submitted')} generating, "
          f"{st.count('failed')} failed, {st.count('pending')} pending; canvas {jobs.get('url', '')}")
    print("\n".join(notes) if notes else "notes: none")


def _probe(p):
    from dvr_cowork.core import probe
    return float(probe(p)["duration"])


def cmd_gen(video, retry=None):
    from dvr_cowork.videokey import video_key
    if Path(video).name.lower() == "audios":
        video = str(Path(video).parent)
    work = ROOT / ".work" / "doc_edit" / video_key(video)
    plan = json.loads((work / "plan.json").read_text("utf-8"))
    vdir, ss = Path(plan.get("video_dir") or video), [s for s in plan["slots"] if s.get("seedance")]
    if not blocks(vdir):
        raise SystemExit(f"STOP: no Seedance block in {prompt_file(vdir)}: missing.py {video} --write first")
    run_gen(vdir, work, {s["seedance"]["id"]: s["seedance"]["clip"] for s in ss}, retry)


# ------------------------------------------------------------------ selftest
def selftest():
    import tempfile

    def mk(line, start, dur, act, src="any"):
        return {"slot": 0, "line": line, "start": start, "dur": dur, "need": "x", "src": src,
                "filter": {"sp": ["lion"], "act": [act]}, "audio": [{"track": 3, "kw": ["a"]}]}
    t, sl = 0.0, []
    for line in range(1, 40):  # story 1 from 60 s: strong lines of 2 x 2.4 s, every other line calm
        for _ in range(2):
            sl.append(mk(line, t, 2.4, "chase" if line % 2 else "walk")); t += 2.4
    for s in sl:
        s["intro"] = s["start"] < 60
    before = json.dumps(sl)
    msg = carve(sl, 60.0, 150.0, "x")
    seeds = [s for s in sl if s.get("seedance")]
    assert sum(s["seedance"]["clip"] for s in seeds) == SEEDANCE_S, msg
    assert all(4 <= s["seedance"]["clip"] <= 9 and 3 <= s["dur"] <= 8 for s in seeds), msg
    assert all(60 <= s["start"] and s["start"] + s["dur"] <= 150 and s["filter"]["pin"] == ["none"] for s in seeds)
    assert seeds[0]["seedance"]["id"] == "seedance1" and abs(sum(s["dur"] for s in sl) - t) < 1e-6
    assert [s["slot"] for s in sl] == list(range(1, len(sl) + 1)) and not any("chain" in s for s in seeds)
    again = json.loads(before)
    carve(again, 60.0, 150.0, "x")
    assert [s.get("seedance") for s in again] == [s.get("seedance") for s in sl], "carve not deterministic"
    one = [mk(1, 60.0, 2.0, "chase")]
    assert carve(one, 60.0, 90.0, "x").startswith("seedance: none") and "seedance" not in one[0]
    st = [mk(1, 60.0, 4.0, "stalk"), mk(2, 64.0, 4.0, "walk")]  # stalking (rình mồi) is strong, walking is not
    carve(st, 60.0, 90.0, "x")
    assert [bool(s.get("seedance")) for s in st] == [True, False] and is_id("c1v1_seedance3") and not is_id("c1v1_3")
    pw = [mk(i, 60.0 + 10 * i, 6.0, "run") for i in range(11)] + [mk(20, 200.0, 6.0, "fight")]
    carve(pw, 60.0, 400.0, "x")  # 66 s fits fewer than 12 units: the late fight is in, the last run is out
    assert pw[-1].get("seedance") and not pw[-2].get("seedance"), "fight must outrank run"
    long_ = [mk(1, 60.0, 14.0, "fight")]
    carve(long_, 60.0, 90.0, "x")
    assert [s["dur"] for s in long_] == [7.0, 7.0] and [s["seedance"]["clip"] for s in long_] == [9, 9]
    # style 2 (user 2026-12-16): the intro's asked shots, then what the library lacks; the rest of the 66 s is saved
    def docs(*rows):
        out, t = [], 0.0
        for i, (dur, st, ask) in enumerate(rows, 1):
            s = mk(i, t, dur, "walk"); t += dur
            s.update(intro=True, status=st, **({"ask": True} if ask else {}))
            out.append(s)
        return out
    di = docs((3.6, "THIEU", True), (5.0, "OK", False), (6.0, "THIEU", False), (4.0, "WEAK", False), (9.0, "THIEU", False))
    m = carve_intro(di, "x")
    assert [bool(s.get("seedance")) for s in di] == [True, False, True, True, False] and "17 s of 66 s (49 s saved)" in m, m
    assert "split the line" in m and di[0]["seedance"] == {"id": "seedance1", "clip": 5}
    re_ = docs((3.6, "THIEU", True), (5.0, "THIEU", False), (6.0, "OK", False), (4.0, "WEAK", False), (9.0, "OK", False))
    assert keep_intro(re_, di, {"seedance2"}) == [] and re_[2]["seedance"]["id"] == "seedance2"  # paid: stays on its slot
    carve_intro(re_, "x")
    assert [(s.get("seedance") or {}).get("id") for s in re_] == ["seedance1", "seedance3", "seedance2", "seedance4", None]
    assert keep_intro(docs((20.0, "OK", False)), di, {"seedance2"}) == ["seedance2"]
    full = docs(*[(8.0, "THIEU", k == 9) for k in range(10)])
    m = carve_intro(full, "x")  # 9 s clips: 7 fit in 66 s, the asked one (last in time) first
    assert sum(bool(s.get("seedance")) for s in full) == 7 and full[9].get("seedance") and "no seconds left" in m, m
    f = dict(zip(FIELDS, ("a lion", "sprints after a zebra", "mane flying", "dust thrown up", "golden hour", "wind")))
    txt = render(long_[0], f)
    assert "safe distant ridge" in render({"filter": {"sp": ["none"]}}, f) and "safe distant ridge" not in txt
    assert txt.count(". ") >= 10 and "\n" not in txt and "Camera behavior: the lens struggling" in txt and "..." not in txt
    pinned = [mk(1, 60.0, 4.0, "chase")]
    pinned[0]["filter"]["pin"] = ["some_clip"]  # a user's pin= is kept, no Seedance THIẾU over it
    carve(pinned, 60.0, 90.0, "x")
    assert "seedance" not in pinned[0] and pinned[0]["filter"]["pin"] == ["some_clip"]
    with tempfile.TemporaryDirectory() as d:  # blocks_of: QC + the txt_text -> blocks() round trip
        from dvr_cowork.prompt_rules import txt_text
        work = Path(d)
        (work / "seedance.txt").write_text("## seedance1\n" + "\n".join(f"{k}: {v}" for k, v in f.items())
                                           + "\n## seedance9\nSubject: x\n", "utf-8")
        errs, rows = blocks_of(long_, work, d, lambda *a: [])
        assert any("seedance9: not a Seedance slot" in e for e in errs) and "seedance2: not written (seedance.txt)" in errs, errs
        assert [r["shot_id"] for r in rows] == ["seedance1"] and rows[0]["dur_s"] == 9
        (work / "missing-prompt.txt").write_text(txt_text(rows), "utf-8")
        assert blocks(work) == [("seedance1", 9, rows[0]["generation_prompt"])], blocks(work)
    assert ASKS.search(NEG.sub("", "an 8 seconds sprint")) and not ASKS.search(NEG.sub("", "wind, no music"))
    assert parse_fields("## c1v1_seedance1\nSubject: a lion.\nmicro: x")["c1v1_seedance1"] == {"Subject": "a lion", "Micro": "x"}
    # gen: a fake CLI; the second run never submits again, a failed shot only on --retry
    global cli
    real, calls = cli, []

    def fake(*a, timeout=None):
        calls.append(a)
        if a[:2] == ("canvas", "create"):
            return {"ok": True, "data": {"project": {"projectId": "P", "webUrl": "u"}}}
        if a[:2] == ("node", "create"):
            if "c1v1_seedance2" in a and first_fail[0] is None:
                first_fail[0] = a[a.index("--submit-id") + 1]
            return {"ok": True, "data": {"node": {"nodeId": "n"}}}
        if a[:2] == ("operation", "wait"):
            if "0" in a:
                return {"ok": False, "error": {"message": "not found"}}
            return ({"ok": True, "data": {"state": "failed", "resources": []}} if a[2] == first_fail[0] else
                    {"ok": True, "data": {"state": "success", "resources": [{"resourceId": "R", "state": "success"}]}})
        if a[:2] == ("resource", "download"):
            Path(a[a.index("--output") + 1]).write_bytes(b"x")
            return {"ok": True, "data": {}}
        raise AssertionError(a)
    with tempfile.TemporaryDirectory() as d:
        vdir, work = Path(d) / "v", Path(d) / "w"
        vdir.mkdir(); work.mkdir()
        (vdir / "missing-prompt.txt").write_text("c1v1_1 | 00:10.0 -> 00:14.0 | 5 s\na veo prompt\n\n"  # not Seedance's
                                                 "c1v1_seedance1 | 01:00.0 -> 01:05.0 | 6 s\na lion runs\n\n"
                                                 "c1v1_seedance2 | 01:05.0 -> 01:10.0 | 6 s\nit fails\n", "utf-8")
        jobs = lambda: json.loads((work / "seedance_jobs.json").read_text("utf-8"))  # noqa: E731
        first_fail = [None]  # the first submission of shot 2 fails, its --retry succeeds
        cli = fake
        try:
            ids = {"c1v1_seedance1": 6, "c1v1_seedance2": 6}
            run_gen(vdir, work, ids, probe=lambda p: 6.0)
            n = sum(a[:2] == ("node", "create") for a in calls)
            assert n == 2 and (vdir / "shots" / "c1v1_seedance1.mp4").exists()
            assert jobs()["shots"]["c1v1_seedance2"]["state"] == "failed"
            run_gen(vdir, work, ids, probe=lambda p: 6.0)
            assert sum(a[:2] == ("node", "create") for a in calls) == 2, "second run submitted again"
            run_gen(vdir, work, ids, retry="c1v1_seedance2", probe=lambda p: 6.0)
            assert sum(a[:2] == ("node", "create") for a in calls) == 3
            try:
                run_gen(vdir, work, {"c1v1_seedance1": 6}, probe=lambda p: 6.0)
                raise AssertionError("an id outside the plan was accepted")
            except SystemExit:
                pass
        finally:
            cli = real
    print("seedance selftest: ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]:
        selftest()
    elif len(a) >= 2 and a[0] == "gen":
        cmd_gen(a[1], a[a.index("--retry") + 1] if "--retry" in a else None)
    else:
        raise SystemExit(__doc__)
