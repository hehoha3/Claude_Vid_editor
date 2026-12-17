"""transcript.md -> one GenMax narrator mp3 per nonblank line: <audios>\\mp3\\1.mp3 ... N.mp3 (input/HUONG_DAN_GENMAX_VOICE.md).

usage: genmax_voice.py AUDIOS... [--voice es2] [--dry-run] [--lines A-B] [--workers 3] [--timeout 300] | --selftest

API (https://genmax.io/llms.txt): POST /v1/text-to-speech/{voice_id} -> 202 {id}; GET /v1/history/{id} until
status completed -> result.audio_url. Header xi-api-key, key in .secrets/genmax.key. Voices: config.toml [genmax.voices]
(name = language + number, e.g. es1); a video gets [genmax].default[<folder language>] unless --voice is given.
Never overwrites an mp3. mp3\\genmax_log.json keeps task id / text / status / credits per line: a rerun skips done lines,
polls tasks still running (no second charge) and resends only failed lines or lines whose text changed. 402 = out of
credits: the whole run stops.
"""
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
API = "https://api.genmax.io"
KEY = ROOT / ".secrets" / "genmax.key"


class OutOfCredits(Exception):
    pass


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def span(text, n):
    """'--lines 3-7' -> range of 1-based line numbers inside 1..n."""
    if not text:
        return range(1, n + 1)
    a, _, b = text.partition("-")
    a, b = int(a), int(b or a)
    if not 1 <= a <= b <= n:
        sys.exit(f"STOP: --lines {text} outside 1-{n}")
    return range(a, b + 1)


def voice_for(audios, cfg, name=None):
    """The voice row of a video: --voice, else the default of its folder language. -> (name, row, language_code)."""
    from dvr_cowork.vtypes import parse
    lang = (parse(Path(audios).parent.name) or {}).get("lang")
    name = name or cfg["default"].get(lang or "")
    if not name:
        sys.exit(f"STOP: {Path(audios).parent.name} has no language in its name: pass --voice <name> "
                 f"({', '.join(cfg['voices'])})")
    if name not in cfg["voices"]:
        sys.exit(f"STOP: voice {name!r} not in config.toml [genmax.voices] ({', '.join(cfg['voices'])})")
    code = re.match(r"[a-z]+", name)[0]
    if lang and code != lang:
        sys.exit(f"STOP: voice {name} speaks {code}, the folder says {lang}")
    return name, cfg["voices"][name], code


def plan(lines, log, out, nums):
    """What each line needs: 'done' (mp3 exists), 'poll' (task sent for this text, not failed), 'send'."""
    todo = {}
    for i in nums:
        e = log.get(str(i), {})
        if (out / f"{i}.mp3").exists():
            todo[i] = "done"
        elif e.get("task_id") and e.get("text") == lines[i - 1] and e.get("status") != "failed":
            todo[i] = "poll"
        else:
            todo[i] = "send"
    return todo


def run(audios, voice=None, dry=False, nums=None, workers=3, timeout=300):
    import requests
    from dvr_cowork.config import load_config
    audios = Path(audios)
    cfg = load_config()["genmax"]
    lines = [l.strip() for l in (audios / "transcript.md").read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    name, v, lang = voice_for(audios, cfg, voice)
    out = audios / "mp3"
    logp = out / "genmax_log.json"
    log = json.loads(logp.read_text("utf-8")) if logp.exists() else {}
    if log.get("_voice") and log["_voice"] != name:
        sys.exit(f"STOP: {logp} was made with voice {log['_voice']}, not {name}: same voice for the whole film")
    rng = span(nums, len(lines))
    todo = plan(lines, log, out, rng)
    send = [i for i, t in todo.items() if t == "send"]
    print(f"{audios.parent.name}: {len(lines)} lines, voice {name} ({v['voice_id']}, {lang}, speed {v['speed']}, "
          f"stability {v['stability']}, {cfg['model_id']}) | done {sum(t == 'done' for t in todo.values())}, "
          f"running {sum(t == 'poll' for t in todo.values())}, to send {len(send)} = "
          f"{sum(len(lines[i - 1]) for i in send)} chars")
    if dry or not (send or "poll" in todo.values()):
        return 0
    if not KEY.exists():
        sys.exit(f"STOP: no API key at {KEY}")
    hdr = {"xi-api-key": KEY.read_text("utf-8").strip()}
    out.mkdir(exist_ok=True)
    log["_voice"] = name
    lock, stop = threading.Lock(), threading.Event()

    def save(i, **kw):
        with lock:
            log.setdefault(str(i), {}).update(kw)
            tmp = logp.with_suffix(".tmp")
            tmp.write_text(json.dumps(log, ensure_ascii=False, indent=1), "utf-8")
            tmp.replace(logp)

    def one(i):
        if stop.is_set():
            return "stopped"
        text = lines[i - 1]
        tid = log.get(str(i), {}).get("task_id") if todo[i] == "poll" else None
        if not tid:
            r = requests.post(f"{API}/v1/text-to-speech/{v['voice_id']}", headers=hdr, timeout=60, json={
                "text": text, "provider": cfg["provider"], "model_id": cfg["model_id"], "language_code": lang,
                "voice_settings": {"stability": v["stability"], "speed": v["speed"]}})
            if r.status_code == 402:
                stop.set()
                raise OutOfCredits(r.text[:200])
            if r.status_code != 202:
                save(i, text=text, status="failed", error=f"HTTP {r.status_code} {r.text[:200]}")
                return "failed"
            tid = r.json()["id"]
            save(i, task_id=tid, text=text, status="pending", voice=name)
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:  # a 429 / 5xx / non-JSON poll is transient: the task is paid already, wait and ask again
                r = requests.get(f"{API}/v1/history/{tid}", headers=hdr, timeout=60)
                t = r.json() if r.ok else {}
            except (requests.RequestException, ValueError):
                t = {}
            if not t:
                time.sleep(6)
                continue
            if t.get("status") == "completed":
                audio = requests.get(t["result"]["audio_url"], timeout=120).content
                if len(audio) < 1000:
                    save(i, status="failed", error=f"audio only {len(audio)} bytes")
                    return "failed"
                part = out / f"{i}.mp3.part"
                part.write_bytes(audio)
                part.replace(out / f"{i}.mp3")  # never over an existing mp3: plan() skipped those
                save(i, status="completed", credits=t.get("credits_deducted"), chars=t.get("characters_used"))
                return "completed"
            if t.get("status") == "failed":
                save(i, status="failed", error=t.get("error"))
                return "failed"
            time.sleep(3)
        save(i, status="processing")  # still running: the next run polls it, no second charge
        return "timeout"

    todo_ids = [i for i, t in todo.items() if t != "done"]
    res = {}
    with ThreadPoolExecutor(workers) as ex:
        futs = {i: ex.submit(one, i) for i in todo_ids}
        for i, f in futs.items():
            try:
                res[i] = f.result()
            except OutOfCredits as e:
                res[i] = "402"
                print(f"STOP: out of credits at line {i} ({e}); top up and run the same command again")
            except Exception as e:  # network / API error of one line: logged, the rest goes on
                res[i] = "error"  # a sent task (task_id) stays 'processing': the next run polls it, never pays twice
                save(i, status="processing" if log.get(str(i), {}).get("task_id") else "failed", error=repr(e)[:200])
    n = len(list(out.glob("*.mp3")))
    bad = {k: [i for i, r in res.items() if r == k] for k in ("failed", "error", "timeout", "402", "stopped")}
    print(f"{'OK' if n == len(lines) else 'NOT DONE'} | {audios.parent.name}: {n}/{len(lines)} mp3, credits "
          f"{sum(e.get('credits') or 0 for k, e in log.items() if k != '_voice')} | "
          + ", ".join(f"{k} {v_}" for k, v_ in bad.items() if v_))
    return 0 if n == len(lines) else 1


def selftest():
    import tempfile
    cfg = {"default": {"en": "en1", "es": "es1"},
           "voices": {"en1": {"voice_id": "A", "speed": 1.14, "stability": 0.5},
                      "es2": {"voice_id": "B", "speed": 0.93, "stability": 0.5}}}
    assert voice_for(r"D:\Chann_1_X\fa2_en_africa_171226_1\audios", cfg)[::2] == ("en1", "en")
    assert voice_for(r"D:\Chann_1_X\fa2_es_africa_171226_1\audios", cfg, "es2")[0] == "es2"
    for bad in ((r"D:\Chann_1_X\fa2_es_africa_171226_1\audios", None),  # es1 missing from voices
                (r"D:\Chann_1_X\fa2_en_africa_171226_1\audios", "es2"),  # language mismatch
                (r"D:\Chann_1_X\africa_121126_2\audios", None)):  # old name, no language
        try:
            voice_for(bad[0], cfg, bad[1])
            raise AssertionError(bad)
        except SystemExit:
            pass
    assert list(span("2-3", 5)) == [2, 3] and list(span("4", 5)) == [4] and list(span(None, 2)) == [1, 2]
    with tempfile.TemporaryDirectory() as d:
        out = Path(d)
        (out / "1.mp3").write_bytes(b"x")
        log = {"2": {"task_id": "t2", "text": "b", "status": "processing"}, "3": {"task_id": "t3", "text": "old"},
               "4": {"task_id": "t4", "text": "d", "status": "failed"}}
        assert plan(["a", "b", "c", "d", "e"], log, out, range(1, 6)) == \
            {1: "done", 2: "poll", 3: "send", 4: "send", 5: "send"}
    print("genmax_voice selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    folders = [a for a in sys.argv[1:] if not a.startswith("--") and a not in
               {arg(k) for k in ("--voice", "--lines", "--workers", "--timeout")}]
    if not folders:
        sys.exit(__doc__)
    rc = 0
    for a in folders:
        rc |= run(a, arg("--voice"), "--dry-run" in sys.argv, arg("--lines"), int(arg("--workers", 3)),
                  int(arg("--timeout", 300)))
    sys.exit(rc)
