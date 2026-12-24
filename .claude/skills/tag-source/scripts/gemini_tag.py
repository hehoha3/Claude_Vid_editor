#!/usr/bin/env python3
"""Gemini as the vision tagger of tag-source batches (user plan 2026-12-24). One pipeline: the batch files + sheets of
`tag_source.py prepare`, the keys of tagger_prompt.md, the result file format and `tag_source.py apply` (clean, vocab,
folder species, YOLO) are the Sonnet tagger's. Gemini only returns data: no file, shell, Resolve or render access.

    gemini_tag.py plan  batch_NN... [--mode auto|sheet|video] [--fps F]   dry run: requests, video s, tokens (est.),
                                                                          quota left; no API call, nothing written
    gemini_tag.py run   batch_NN... [--mode ...] [--fps F] [--model M] [--no-apply] [--no-yolo] [--force]
    gemini_tag.py quota                                                   tag requests today (Pacific day), blocks
    gemini_tag.py unblock <model>                                         after a 401/403/404 was fixed

Modes: sheet = the 2x2 contact sheet prepare made (4 JPEG frames, scenery / still animals); video = a silent 480p
MP4 proxy of the whole clip sampled by Gemini at --fps (default 1); auto = video for action-folder clips and new AI
clips in _check (seen whole: morph, extra animals), else sheet. Proxy = whole clip, first frame = 0 s, PTS kept
(VFR too), so Gemini's ms are source time (offset 0); no audio is sent: tags get audio="unchecked".
A batch: claim (SQLite lease: two sessions never send the same batch) -> per request: status "sent" -> answer checked
-> good rows saved in batch_NN_gemini.json (status "saved") -> all rows done -> batch_NN_result.json -> apply.
A rerun reads the saved answers: 0 calls. A row gets 2 generations at most (retry / fallback / re-ask included);
still invalid -> left untagged and named, never looped. Errors: send()."""
import base64
import hashlib
import json
import math
import os
import random
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "gemini-assist" / "scripts"))
import gemini_bridge as gb  # noqa: E402
import tag_source as ts  # noqa: E402
from scan_source import ROOTS, fast_hash, load_config  # noqa: E402

ROOT = HERE.parents[3]
# config.toml [gemini_tag]: requests_per_day = the TAG share of the project's daily quota (3 until the real limit is
# known, plan 2026-12-24); tier "free" -> cost 0 USD, "paid" -> price table, else unknown; fallback only after tests.
CFG = {"model": gb.LITE, "fallback": "", "requests_per_day": 3, "tier": "unknown", "thinking": "low",
       **load_config().get("gemini_tag", {})}
PRICE = {"gemini-3.5-flash-lite": (0.30, 2.50), "gemini-3.1-flash-lite": (0.25, 1.50)}  # USD / 1M in, out (paid)
SHEETS_PER_REQ, VIDEOS_PER_REQ, MAX_MB = 10, 4, 12  # 12 MB raw = ~16 MB base64 < the 20 MB inline request cap
DB = ts.WORK / "gemini.sqlite3"
PROXY = ts.WORK / "proxy"
LOG = ROOT / ".work" / "gemini" / "usage.jsonl"  # shared with gemini_bridge: one daily count for every session
PT = ZoneInfo("America/Los_Angeles")  # Gemini daily quotas reset at midnight Pacific
SCHEMA_V = "gtag-1"
ROLES = ["establishing", "buildup", "action", "aftermath", "detail"]
EST = {"sheet": 1100, "frame": 70, "prompt": 1800, "out": 350}  # tokens, estimates until usage.jsonl has real rows


class Stop(Exception):
    """End the run now (quota, blocked route, config error); finished work is already saved."""


def keys_text():
    """The key definitions of tagger_prompt.md: one vocabulary for both taggers."""
    t = (HERE.parent / "tagger_prompt.md").read_text("utf-8")
    return t[t.index("with exactly these keys:") + 24:t.index("Retag rows:")].strip()


TASK = """You tag wildlife documentary clips for an editor. Each ITEM block gives a clip id, its source (real camera
footage or ai-generated), the user's folder and the duration, then its media: an IMAGE = a 2x2 contact sheet of 4
frames numbered 1-4 (top-left, top-right, bottom-left, bottom-right) at 15/40/65/90 % of the clip, or a VIDEO = the
whole clip without sound. Tag only what you SEE; never tag from a file name.
Folder = a rough hint, often wrong or too broad (folder "thomson's gazelle" held impala, "mountain goat" held ibex;
B3 2026-12-24): name the species from the picture (horns, coat, markings, shape); the folder only breaks a tie.
Picture and folder differ -> the picture wins, add "folder_mismatch" to review. This overrides the species rule below.
shot_size = the main subject's size in the frame: wide = under ~1/3 of the frame height, or a landscape; medium = ~1/3
of the height up to the whole body filling it; close_up = head / part of the body fills it; extreme_close = a small
detail (eye, insect, flower); aerial = seen from a drone / high above.
carry_young = a parent carrying its OWN young; a predator carrying or dragging prey = walk (+ eat if it feeds), the
prey species added to species (batch_1321 2026-12-24: a tiger carrying a carcass was tagged carry_young).
For a VIDEO, "frame 1-4" of phase and good = the moments at 15/40/65/90 % of its duration, and also give
 segments: what happens, in source milliseconds, in_ms < out_ms, inside [0, duration_ms]; action (same words),
   direction, outcome (predation only, else none), evidence_ms = 1-3 moments inside the segment that show it.
 best_ranges: usable stretches (subject clear, sharp, no deformation) in ms, role establishing|buildup|action|
   aftermath|detail. Times only as fine as the frames you saw.
Outcome: a lunge or a grab is not a catch, a held animal is not dead. End not shown, occluded or cut early ->
"unknown" and put "outcome_occluded" or "end_missing" in review.
review: short flags for a human (outcome_occluded, end_missing, species_unsure, ...), [] if none.
Answer: a JSON array, one object per ITEM, "id" exactly as given, with these keys:
"""


def prompt_hash(video):
    return hashlib.sha1((TASK + keys_text() + json.dumps(schema(video), sort_keys=True)).encode()).hexdigest()[:8]


def schema(video):
    enum = lambda k: {"type": "string", "enum": sorted(ts.VOCAB[k])}  # noqa: E731
    ms = {"type": "integer", "minimum": 0}
    item = {"id": {"type": "string"}, "species": {"type": "array", "items": {"type": "string"}},
            "caption": {"type": "string"}, "sure": {"type": "boolean"},
            "good": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 4}},
            "phase": {"type": "array", "items": enum("action"), "minItems": 4, "maxItems": 4},
            "review": {"type": "array", "items": {"type": "string"}}}
    item |= {k: {"type": "array", "items": enum(k)} if k in ts.LISTS else enum(k) for k in ts.VOCAB}
    if video:
        item["segments"] = {"type": "array", "items": {"type": "object", "required": ["in_ms", "out_ms", "action"],
                            "properties": {"in_ms": ms, "out_ms": ms, "action": enum("action"),
                                           "direction": enum("direction"), "outcome": enum("outcome"),
                                           "evidence_ms": {"type": "array", "items": ms}}}}
        item["best_ranges"] = {"type": "array", "items": {"type": "object", "required": ["in_ms", "out_ms", "role"],
                               "properties": {"in_ms": ms, "out_ms": ms,
                                              "role": {"type": "string", "enum": ROLES}}}}
    return {"type": "array", "items": {"type": "object", "properties": item, "required": list(item)}}


# ---------------------------------------------------------------------------------------------- quota, routes, claims
def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=15, isolation_level=None)
    c.execute("pragma journal_mode=wal")
    c.executescript("create table if not exists jobs(batch text primary key, status text, owner text, lease real,"
                    " at text); create table if not exists routes(model text primary key, until real, reason text,"
                    " fails integer default 0);")
    return c


def pt_day(row):
    t = datetime.fromisoformat(row["utc"]) if "utc" in row else \
        datetime.strptime(row["ts"], "%Y-%m-%d %H:%M").astimezone()  # bridge rows: local time, no zone
    return t.astimezone(PT).date()


def spent(model):
    """Tag requests of this model today (Pacific day), failed ones too, from the shared usage log."""
    today = datetime.now(PT).date()
    rows = (json.loads(x) for x in LOG.read_text("utf-8").splitlines() if x.strip()) if LOG.exists() else ()
    return sum(1 for r in rows if r.get("task") == "tag" and r.get("model") == model and pt_day(r) == today)


def blocked(model):
    """(until, reason) of a blocked route, else None. Read-only: no database is made by a dry run."""
    if not DB.exists():
        return None
    row = db().execute("select until, reason from routes where model=?", (model,)).fetchone()
    return row if row and row[0] and row[0] > time.time() else None


def block(model, until, reason):
    db().execute("insert into routes(model, until, reason, fails) values(?,?,?,0) on conflict(model) do update set "
                 "until=excluded.until, reason=excluded.reason, fails=0", (model, until, reason))


def service_fail(model):
    """3 service errors in a row -> route paused 10 min; the next run is the one recovery probe."""
    c = db()
    c.execute("insert into routes(model, fails) values(?,1) on conflict(model) do update set fails=fails+1", (model,))
    if c.execute("select fails from routes where model=?", (model,)).fetchone()[0] >= 3:
        block(model, time.time() + 600, "3 service errors in a row")


def next_pt_midnight():
    n = datetime.now(PT)
    return (n + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def claim(batch, force=False, lease=900):
    """-> True when this process now owns the batch. False: done, busy elsewhere, or uncertain (named)."""
    me = f"{os.getpid()}@{os.environ.get('COMPUTERNAME', '')}"
    c = db()
    c.execute("begin immediate")  # one claimer at a time across processes
    why = None
    try:
        row = c.execute("select status, owner, lease from jobs where batch=?", (batch,)).fetchone()
        if row and row[0] == "applied" and not force:
            why = f"{batch}: already applied"
        elif row and row[2] and row[2] > time.time() and row[1] != me:
            why = f"{batch}: busy, claimed by {row[1]} (lease ends {time.strftime('%H:%M', time.localtime(row[2]))})"
        elif row and row[0] == "sent" and not force:  # sent, answer never saved: crash or kill mid-call
            why = (f"UNCERTAIN {batch}: a request was sent and its answer is unknown; check {LOG} (task tag, id "
                   f"{batch}), then rerun with --force to send it again")
        else:
            c.execute("insert into jobs(batch, status, owner, lease, at) values(?,?,?,?,?) on conflict(batch) do "
                      "update set status=excluded.status, owner=excluded.owner, lease=excluded.lease, at=excluded.at",
                      (batch, "claimed", me, time.time() + lease, datetime.now().isoformat(timespec="seconds")))
    finally:
        c.execute("rollback" if why or sys.exc_info()[0] else "commit")
    if why:
        print(why)
    return why is None


def mark(batch, status, release=False):
    db().execute("update jobs set status=?, at=?" + (", lease=0" if release else "") + " where batch=?",
                 (status, datetime.now().isoformat(timespec="seconds"), batch))


def log(row):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": time.strftime("%Y-%m-%d %H:%M"), "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "task": "tag", **row}
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def cost(model, st):
    """(real USD, USD at the paid price): thoughts are billed as output once (candidates exclude them)."""
    p = PRICE.get(model)
    eq = round((st["in"] * p[0] + (st["out"] + st["thoughts"]) * p[1]) / 1e6, 6) if p else None
    return (0.0 if CFG["tier"] == "free" else eq if CFG["tier"] == "paid" else None), eq


def gate(model):
    """Before anything is marked sent: a blocked route or a used-up day stops the run (Stop), nothing is spent."""
    b = blocked(model)
    if b:
        raise Stop(f"{model} blocked until {time.strftime('%Y-%m-%d %H:%M', time.localtime(b[0]))}: {b[1]}")
    if spent(model) >= int(CFG["requests_per_day"]):
        raise Stop(f"{model}: {spent(model)}/{CFG['requests_per_day']} tag requests used today (Pacific day); "
                   "config.toml [gemini_tag] requests_per_day once the real quota is known")


def send(body, model, rid, meta, batch):
    """One request (gate first, status "sent" while it is out). Raises Stop for 429 / 4xx / blocked / budget,
    ApiError for a 503 / 5xx / timeout the caller may retry once."""
    gate(model)
    mark(batch, "sent")
    t0 = time.time()
    try:
        resp = gb.call(gb.secret(), gb.API + model + ":generateContent", body, timeout=240)
    except gb.ApiError as e:
        mark(batch, "claimed")  # the answer is known: an error, nothing to reconcile
        log({"id": rid, "model": model, **meta, "code": e.code, "ms": int((time.time() - t0) * 1000)})
        if e.code == 429:
            until = next_pt_midnight() if e.daily else time.time() + (e.retry_after or 60)
            block(model, until, "429 daily quota" if e.daily else f"429 rate, retry after {e.retry_after or 60:.0f} s")
            raise Stop(f"{model}: 429 ({'daily quota' if e.daily else 'rate'}): queue kept, retry later") from None
        if e.code in (400, 401, 403, 404):
            block(model, 4e9 if e.code != 400 else time.time() + 60, f"HTTP {e.code}: {str(e)[:160]}")
            raise Stop(f"{model}: {e} -> fix the config / request, then `gemini_tag.py unblock {model}`") from None
        service_fail(model)
        raise
    _, st = gb.extract(resp)
    real, eq = cost(model, st)
    log({"id": rid, "model": model, "model_real": resp.get("modelVersion"), **meta, "code": 200,
         **{k: st[k] for k in ("in", "cached", "out", "thoughts")}, "finish": st["finish"],
         "ms": int((time.time() - t0) * 1000), "usd": real, "usd_equiv": eq})
    db().execute("update routes set fails=0 where model=?", (model,))
    return resp


# --------------------------------------------------------------------------------------------------------- media
def b64(data):
    return base64.b64encode(data).decode("ascii")


def proxy(src, dur, dst, fps):
    """Silent 480p H.264 of the whole clip (first frame = 0 s, PTS kept); its duration must match the source."""
    if dst.exists():
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".part.mp4")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-an", "-sn", "-dn",
                        "-vf", f"setparams=color_trc=bt709,scale=-2:480,fps={max(4, math.ceil(fps * 2))}",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-pix_fmt", "yuv420p", str(tmp)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    got = probe_duration(tmp) if r.returncode == 0 and tmp.exists() else None
    if got is None or abs(got - dur) > max(0.5, 0.02 * dur):
        tmp.unlink(missing_ok=True)
        return None
    tmp.replace(dst)
    return dst


def probe_duration(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def mode_of(r, path, mode):
    if mode != "auto":
        return mode
    held = path.replace("\\", "/").startswith("_check/") and r["source"] == "ai"
    return "video" if r.get("folder_action") or held else "sheet"


def ready(r, path):
    """The file the batch row names, still the same content and finished writing -> Path, else (None, why)."""
    src = ROOTS[r["root"]][0] / path
    try:
        if time.time() - src.stat().st_mtime < 30:
            return None, "PENDING still being written"
        if fast_hash(src) != r["id"]:
            return None, "content changed since scan (scan-source first)"
    except FileNotFoundError:
        return None, "file gone (scan-source)"
    except OSError as e:  # NAS link lost / locked: no tag, no new label, try again later
        return None, f"PENDING unreadable ({type(e).__name__})"
    return src, ""


# --------------------------------------------------------------------------------------------------------- answers
def check(item, r, video):
    """One answer object -> (row for batch_NN_result.json, problems). Never invents: bad times are dropped, a
    catch / kill without evidence inside its segment becomes unknown."""
    t = {k: v for k, v in item.items() if k not in ("id", "segments", "best_ranges")}
    bad = [] if (t.get("caption") or "").strip() else ["no caption"]
    review = [x for x in t.pop("review", None) or [] if isinstance(x, str)]
    if video:
        dur, segs = int(r["duration"] * 1000), []
        for s in item.get("segments") or []:
            a, b = s.get("in_ms"), s.get("out_ms")
            if not (isinstance(a, int) and isinstance(b, int) and 0 <= a < b <= dur + 100):
                review.append("segment_time_dropped")  # never stored: a wrong time would cut a wrong range
                continue
            ev = [e for e in s.get("evidence_ms") or [] if isinstance(e, int) and a <= e <= b]
            seg = {"in_ms": a, "out_ms": min(b, dur), "action": s.get("action"), "evidence_ms": ev}
            for k in ("direction", "outcome"):
                if s.get(k):
                    seg[k] = s[k]
            if seg.get("outcome") in ("catch", "kill") and not ev:
                seg["outcome"], review = "unknown", review + ["outcome_no_evidence"]
            segs.append(seg)
        if t.get("outcome") in ("catch", "kill") and not any(s.get("outcome") == t["outcome"] for s in segs):
            t["outcome"], review = "unknown", review + ["outcome_no_evidence"]
        ranges = [(x["in_ms"], min(x["out_ms"], dur)) for x in item.get("best_ranges") or []
                  if isinstance(x.get("in_ms"), int) and isinstance(x.get("out_ms"), int)
                  and 0 <= x["in_ms"] < x["out_ms"] <= dur + 100]
        if ranges:
            a, b = max(ranges, key=lambda x: x[1] - x[0])
            if b - a >= 1000:
                t["best_s"] = [a / 1000, b / 1000]
        t["segments"] = segs
        seen = sum(s["out_ms"] - s["in_ms"] for s in segs)  # live 2026-12-24: segments stopped at 7 of 10 s
        if seen < 0.8 * dur:
            review.append("segments_partial")
    t["review"] = sorted(set(review))
    t["audio"] = "unchecked"
    return t, bad


def parse(resp, ids):
    """Answer text -> ({client id: object}, problems). Wrong / repeated ids are dropped, both copies of a repeat."""
    text, st = gb.extract(resp)
    if st["finish"] not in ("STOP", ""):
        return {}, [f"finish {st['finish']}"]
    try:
        arr = json.loads(text)
    except ValueError:
        return {}, ["invalid JSON"]
    if not isinstance(arr, list):
        return {}, ["answer is not a list"]
    got, seen, bad = {}, set(), []
    for o in arr:
        i = o.get("id") if isinstance(o, dict) else None
        if i not in ids:
            bad.append(f"unknown id {i!r}")
        elif i in seen:
            got.pop(i, None)
            bad.append(f"repeated id {i}")
        else:
            got[i] = o
        seen.add(i)
    return got, bad


# --------------------------------------------------------------------------------------------------------- one batch
def raw_path(batch):
    return ts.WORK / "gemini" / f"{batch}.json"  # a sub-folder: prepare globs batch_*.json in WORK itself


def raw_of(batch):
    p = raw_path(batch)
    return json.loads(p.read_text("utf-8")) if p.exists() else {"items": {}, "failed": {}, "gens": {}}


def save_raw(batch, raw):
    p = raw_path(batch)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(p)


def groups(todo):
    """Rows -> requests: up to 10 sheets, or up to 4 videos under MAX_MB."""
    out, cur, size, kind = [], [], 0, None
    for row, mode, media in todo:
        n = len(media) if mode == "sheet" else media.stat().st_size
        if cur and (mode != kind or len(cur) >= (SHEETS_PER_REQ if mode == "sheet" else VIDEOS_PER_REQ)
                    or size + n > MAX_MB << 20):
            out.append(cur)
            cur, size = [], 0
        cur.append((row, mode, media))
        size, kind = size + n, mode
    return out + ([cur] if cur else [])


def body_of(group, fps, video):
    parts = []
    for i, (r, mode, media) in enumerate(group, 1):
        parts.append({"text": f"=== ITEM c{i:02d} | source {r['source']} | folder hint {r.get('folder')} | "
                              f"duration_ms {int(r['duration'] * 1000)} | {mode.upper()} ==="})
        if mode == "sheet":
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64(media)}})
        else:
            parts.append({"inline_data": {"mime_type": "video/mp4", "data": b64(media.read_bytes())},
                          "video_metadata": {"fps": fps}})
    gen = {"responseMimeType": "application/json", "responseJsonSchema": schema(video),
           # a cap, not a cost: thoughts count inside it (3.1 Lite, live 2026-12-24: 1577 thought tokens cut a 1-clip answer)
           "maxOutputTokens": 4096 + 700 * len(group), "thinkingConfig": {"thinkingLevel": CFG["thinking"]}}
    return {"systemInstruction": {"parts": [{"text": gb.SYSTEM}]},
            "contents": [{"role": "user", "parts": parts + [{"text": "TASK:\n" + TASK + keys_text()}]}],
            "generationConfig": gen}


def media_of(rows, mode, fps, paths):
    """-> ([(row, mode, bytes | proxy Path)], {id: why skipped})."""
    todo, skip = [], {}
    for r in rows:
        src, why = ready(r, paths[r["id"]])
        if not src:
            skip[r["id"]] = why
            continue
        m = mode_of(r, paths[r["id"]], mode)
        if m == "sheet":
            img = Path(r["image"])
            if not img.exists() and not ts.sheet(src, r["duration"], img):
                skip[r["id"]] = "sheet failed"
                continue
            todo.append((r, m, img.read_bytes()))
        else:
            p = proxy(src, r["duration"], PROXY / f"{r['id']}.mp4", fps)
            if not p:
                skip[r["id"]] = "proxy failed (unreadable / broken / duration mismatch)"
                continue
            todo.append((r, m, p))
    return todo, skip


def paths_of(rows):
    out = {}
    for name in {r["root"] for r in rows}:
        clips = ts.load(ROOTS[name][0])["clips"]
        out |= {r["id"]: clips[r["id"]]["path"] for r in rows if r["root"] == name and r["id"] in clips}
    return out


def run_batch(batch, mode="auto", fps=1.0, model=None, force=False, do_apply=True, yolo=True):
    model = model or CFG["model"]
    if (ts.WORK / f"{batch}_result.json").exists():  # never replaced, --force or not
        print(f"{batch}: a result file exists already (Sonnet or an earlier run): `tag_source.py apply {batch}`")
        return
    if not claim(batch, force):
        return
    try:
        rows = json.loads((ts.WORK / f"{batch}.json").read_text("utf-8"))
        raw, paths = raw_of(batch), paths_of(rows)
        if force:  # the user's word: failed rows get 2 new generations (saved answers stay)
            raw["failed"], raw["gens"] = {}, {}
        open_ = [r for r in rows if r["id"] in paths and r["id"] not in raw["items"] and r["id"] not in raw["failed"]]
        todo, skip = media_of(open_, mode, fps, paths)
        skip |= {r["id"]: "no longer in the index" for r in rows if r["id"] not in paths}
        raw["failed"] |= {k: v for k, v in skip.items() if not v.startswith("PENDING")}  # broken / gone: never sent
        calls = 0
        for g in groups(todo):
            while g:
                video = g[0][1] == "video"
                ids = {f"c{i:02d}": r for i, (r, _, _) in enumerate(g, 1)}
                meta = {"input": g[0][1], "fps": fps if video else None, "items": len(g),
                        "schema": SCHEMA_V, "prompt": prompt_hash(video)}
                body = body_of(g, fps, video)
                asked = model
                try:
                    resp = send(body, model, batch, meta, batch)
                except gb.ApiError as e:  # 503 / 5xx / timeout: ONE more try, on the tested fallback if there is one
                    asked = CFG["fallback"] or model
                    print(f"{batch}: {model} {str(e)[:120]}; one more try on {asked}")
                    time.sleep(random.uniform(2, 6))
                    try:
                        resp = send(body, asked, batch, meta | {"retry": 1}, batch)
                    except gb.ApiError as e2:
                        save_raw(batch, raw)
                        raise Stop(f"{asked}: {str(e2)[:160]}; batch kept for later") from None
                calls += 1
                for r, _, _ in g:  # a generation = an answer received (2 per row at most)
                    raw["gens"][r["id"]] = raw["gens"].get(r["id"], 0) + 1
                got, problems = parse(resp, ids)
                real = resp.get("modelVersion") or asked
                for cid, r in ids.items():
                    if cid not in got:
                        continue
                    row, bad = check(got[cid], r, video)
                    if bad:
                        problems += [f"{r['id'][:8]}: {'; '.join(bad)}"]
                        continue
                    row["by"] = {"model": real, "asked": asked, "input": "video" if video else "sheet",
                                 "fps": fps if video else None, "schema": SCHEMA_V, "prompt": meta["prompt"],
                                 "at": datetime.now().date().isoformat()}
                    raw["items"][r["id"]] = row
                save_raw(batch, raw)  # every checked answer is on disk before anything is applied
                mark(batch, "saved")
                if problems:
                    print(f"{batch}: {len(problems)} problems: {'; '.join(problems[:6])}")
                g = [x for x in g if x[0]["id"] not in raw["items"] and raw["gens"][x[0]["id"]] < 2]  # re-ask once
        for r in rows:
            if r["id"] not in raw["items"] and raw["gens"].get(r["id"], 0) >= 2:
                raw["failed"][r["id"]] = "no valid answer in 2 generations"
        save_raw(batch, raw)
        pending = [r["id"] for r in rows if r["id"] not in raw["items"] and r["id"] not in raw["failed"]]
        print(f"{batch}: {len(raw['items'])}/{len(rows)} tagged, {calls} requests now"
              + (f" | failed {len(raw['failed'])}: " + "; ".join(f"{k[:8]} {v}" for k, v in list(raw["failed"].items())[:6])
                 if raw["failed"] else "")
              + (f" | pending {len(pending)}: " + "; ".join(f"{k[:8]} {skip.get(k, 'later')}"
                                                           for k in pending[:6]) if pending else ""))
        if pending or not do_apply or not raw["items"]:
            mark(batch, "saved", release=True)
            return
        res = ts.WORK / f"{batch}_result.json"
        res.write_text(json.dumps(raw["items"], ensure_ascii=False, indent=1), "utf-8")
        done = ts.apply(batch)
        readback(rows, raw)
        mark(batch, "applied", release=True)
        for r in rows:  # the job's own temp proxies
            (PROXY / f"{r['id']}.mp4").unlink(missing_ok=True)
        if done and yolo:
            ts.measure(done)
    except Stop:
        mark(batch, "saved", release=True)
        raise
    except BaseException:  # killed / bug: lease freed; a request still "sent" makes the next run say UNCERTAIN
        db().execute("update jobs set lease=0 where batch=?", (batch,))
        raise


def readback(rows, raw):
    """The index as doc-edit reads it (scan_source.index_of): every applied row carries Gemini's tags."""
    n = 0
    for name in {r["root"] for r in rows}:
        clips = ts.load(ROOTS[name][0])["clips"]
        n += sum(1 for r in rows if r["root"] == name and r["id"] in raw["items"]
                 and ((clips.get(r["id"]) or {}).get("tags") or {}).get("v") == ts.V)
    print(f"readback: {n}/{len(raw['items'])} answers are tags in the index")


def plan(batches, mode, fps):
    """Dry run: no call, no file, no database."""
    model = CFG["model"]
    tot = {"rows": 0, "saved": 0, "sheet": 0, "video": 0, "video_s": 0.0, "requests": 0, "tokens": 0}
    for b in batches:
        rows = json.loads((ts.WORK / f"{b}.json").read_text("utf-8"))
        raw, paths = raw_of(b), paths_of(rows)
        open_ = [r for r in rows if r["id"] in paths and r["id"] not in raw["items"]]
        tot["rows"] += len(rows)
        tot["saved"] += len(rows) - len(open_)
        by = {"sheet": [], "video": []}
        for r in open_:
            by[mode_of(r, paths[r["id"]], mode)].append(r)
        tot["sheet"] += len(by["sheet"])
        tot["video"] += len(by["video"])
        vs = sum(r["duration"] for r in by["video"])
        tot["video_s"] += vs
        req = math.ceil(len(by["sheet"]) / SHEETS_PER_REQ) + math.ceil(len(by["video"]) / VIDEOS_PER_REQ)
        tot["requests"] += req
        tot["tokens"] += (req * EST["prompt"] + len(by["sheet"]) * EST["sheet"] + int(vs * fps * EST["frame"])
                          + len(open_) * EST["out"])
    left = int(CFG["requests_per_day"]) - spent(model)
    print(f"plan {model} ({mode}, {fps} fps): {tot['rows']} rows, {tot['saved']} answered before (0 calls), "
          f"{tot['sheet']} sheets + {tot['video']} videos ({tot['video_s']:.0f} s) -> {tot['requests']} requests, "
          f"~{tot['tokens']:,} tokens (estimate); tag quota left today {left}/{CFG['requests_per_day']}"
          + (f"; BLOCKED: {blocked(model)[1]}" if blocked(model) else "")
          + ("; over today's quota: the run stops there, the rest waits" if tot["requests"] > left else ""))
    return tot


def quota():
    for m in dict.fromkeys([CFG["model"]] + ([CFG["fallback"]] if CFG["fallback"] else [])):
        b = blocked(m)
        print(f"{m}: {spent(m)}/{CFG['requests_per_day']} tag requests today (Pacific day), tier {CFG['tier']}"
              + (f", BLOCKED until {time.strftime('%Y-%m-%d %H:%M', time.localtime(b[0]))}: {b[1]}" if b else ""))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    cmd = a[0] if a else "quota"
    val = lambda f, d: a[a.index(f) + 1] if f in a else d  # noqa: E731
    bs = [x for x in a[1:] if x.startswith("batch_")]
    md, fp = val("--mode", "auto"), float(val("--fps", 1))
    assert md in ("auto", "sheet", "video"), "--mode auto|sheet|video"
    if cmd == "plan":
        plan(bs, md, fp)
    elif cmd == "run":
        try:
            for b in bs:
                run_batch(b, md, fp, val("--model", None), "--force" in a, "--no-apply" not in a, "--no-yolo" not in a)
        except Stop as e:
            print(f"STOP: {e}")
            sys.exit(2)
    elif cmd == "unblock":
        db().execute("update routes set until=0, fails=0 where model=?", (a[1],))
        print(f"{a[1]}: unblocked")
    else:
        quota()
