from __future__ import annotations

from datetime import datetime
import re
import subprocess
from pathlib import Path
from .core import (Stop, atomic_text, digest, event, lock, numbered, object_hash,
                   probe, prod, read_json, run, stamp, unchanged, video_path, write_json, day_project)
from .story import build, load_plan, pinned_profile, prompt_text, region_locks
from ..prompt_rules import PROMPT_FILES, txt_text, dur_s, shot_id, shot_size
from .. import duration
from ..vtypes import MIN_MINUTES, shot_media


ROTATION=("migration","lost","predator","mother","throne")


def next_video(key, region="frozen", base="D:/", lang="en"):
    """One call for /create-doc-mov Chann_N: channel dir, next a_<lang>_<region>_DDMMYY_N (user 2026-11-12 type prefix, 2026-11-17 en|es), recent
    archetypes/casts. Skips _pushed."""
    import re
    from datetime import datetime
    m=re.fullmatch(r"(?i)chann_(\d+)",key)
    if not m: raise Stop(f"Channel key must look like Chann_1, got {key!r}")
    roots=[p for p in Path(base).glob(f"Chann_{m[1]}_*") if p.is_dir()]
    if len(roots)!=1: raise Stop(f"Expected one {base}Chann_{m[1]}_* folder, found {[str(p) for p in roots]}")
    root=roots[0]; today=datetime.now().strftime("%d%m%y")
    from ..vtypes import folder
    name=lambda n: folder("full_ai",region,today,n,lang)
    folders=[p for d in (root,root/"_done") if d.is_dir() for p in d.iterdir() if p.is_dir() and p.name.lower()!="_pushed"]
    # each channel numbers its own day (user 2026-11-09), as create-doc-mov new_video.py: Chann_3's first film is _1
    from ..videokey import day_index
    n=day_index(today,root)
    recent=[]
    for p in sorted(folders,key=lambda p:p.stat().st_mtime,reverse=True):
        src=p/".production/story.json"
        if src.is_file() and len(recent)<6:
            s=read_json(src)
            recent.append({"folder":p.name,"title":s.get("title"),"archetype":s.get("archetype"),
                           "cast":[c.get("species") for c in s.get("characters",[])]})
    last=next((r["archetype"] for r in recent if r["archetype"] in ROTATION),None)
    return {"channel_dir":str(root),"next_video":str(root/name(n)),"resolve_project":day_project(name(n)),
            "next_archetype":ROTATION[(ROTATION.index(last)+1)%5] if last else ROTATION[0],"recent":recent}


def initialize(video, minutes=None, title=None, region=None, profile="full_ai", duration_text=None):
    """duration_text: the user's words ("1h", "exact 10m", "8-12m"); default natural `minutes`."""
    import math
    from ..profile import create
    v=video_path(video)
    source=prod(v)/"story.json"
    if source.exists():
        raise Stop(f"Already initialized: {source}")
    intent=duration.parse(duration_text) if duration_text else None
    if minutes is None and intent:
        minutes=intent["nominal_s"]/60
    if minutes is not None and not math.isfinite(minutes):
        raise Stop("minutes must be a number")
    # Pins the profile first (video.project.json + .production/profile.lock.json): later profile edits never move this film.
    minutes=create(v,profile,region,minutes,title)["target_minutes"]
    # audios/ holds only the four compiled Markdown files; the user creates voice/ (MP3s) and music/ later.
    for folder in ("audios","shots",".production"):
        (v/folder).mkdir(parents=True,exist_ok=True)
    # This is deliberately a contract, not a machine-generated imitation of an existing film.
    intent=intent or duration.parse(f"{minutes:g}m")
    duration.record(v,intent,file=prod(v)/"duration.json",floor_s=MIN_MINUTES*60)
    write_json(source, {"schema":2,"title":title or v.name,"target_minutes":minutes,"duration":intent["text"],"fps":24,"wpm":155,
        "premise":"", "central_question":"", "payoff":"", "characters":[],"environment":"","geography":"",
        "synthetic_disclosure":"An original AI-generated wildlife dramatization; not footage of a documented event.",
        "scenes":[]})
    event(v,"WRITING_STORY")
    out={"source":str(source),"next":"Write complete original story and shot specifications, then build."}
    try: region_locks(read_json(v/"video.project.json").get("region_id"))
    except Stop as e: out["reminder"]=str(e)  # user 2026-11-05: remind until amazon / africa locks exist
    return out


def conform(video):
    v=video_path(video)
    with lock(prod(v)/"files.lock"):
        source=read_json(prod(v)/"story.json")
        if object_hash(source)==read_json(prod(v)/"plan.json")["source_hash"]:
            load_plan(v)  # guards hand-edited Markdown; an edited source (re-time) is rebuilt from real durations below
        folder=v/"voice" if (v/"voice").is_dir() or not (v/"audios/mp3").is_dir() else v/"audios/mp3"  # legacy folders
        paths=numbered(folder,".mp3",sum(len(sc["voice"]) for sc in source["scenes"]))
        media={}
        failures=[]
        for i,path in paths.items():
            try:
                m=probe(path,decode=True)
                if not m["audio"] or m["video"]:
                    raise Stop("Expected audio-only MP3")
                media[str(i)]={"path":str(path),**m}
            except Stop as e:
                failures.append(f"{path.name}: {e}")
        if failures:
            raise Stop("Audio problems:\n"+"\n".join(failures))
        new=build(v,[media[str(i)]["duration"] for i in paths])
        write_json(prod(v)/"voice_media.json",media)
        if source.get("duration"):  # films pinned before 2026-12-09 have no request words: no manifest, old policy
            duration.record(v,duration.parse(source["duration"]),file=prod(v)/"duration.json",floor_s=MIN_MINUTES*60,
                            lang=source.get("lang","en"),planned_s=new["runtime_f"]/new["fps"],
                            narrator_s=sum(m["duration"] for m in media.values()))
        event(v,"VOICE_CONFORMED",plan_hash=object_hash(new),source_hash=new["source_hash"],voice_blocks=len(media))
        return {"blocks":len(media),"occupancy":new["voice_occupancy"],"runtime_s":new["runtime_f"]/new["fps"]}


def missing_prompts(video, reissue=False, only=None, renumber=False):
    v=video_path(video)
    plan=load_plan(v,conformed=True)
    receipt=prod(v)/"voice_receipt.json"
    if not receipt.exists():
        raise Stop("Place and verify narrator A2 before issuing generation prompts")
    vo=read_json(receipt)
    if vo.get("plan_hash")!=object_hash(plan) or vo.get("verified")!=len(plan["voice"]):
        raise Stop("Narrator A2 receipt does not match this conformed plan")
    assert_voice_media(v,plan)
    frozen=prod(v)/"manifest.json"
    if frozen.exists() and renumber:
        # Explicit user request only (2026-11-09, v2 -> v3 shot layout): allowed while no shot exists; old manifest kept.
        if media:=shot_media(v):
            raise Stop(f"--renumber refused: shots/ holds {len(media)} generated clip(s); their IDs are issued")
        frozen.rename(frozen.with_name(f"manifest.{datetime.now():%Y%m%d_%H%M%S}.json"))
    if frozen.exists() and reissue:
        # Explicit user request only: same slot→ID mapping, new text; the old manifest is kept, never deleted.
        old=read_json(frozen)
        if [r["slot"] for r in old["rows"]]!=[s["id"] for s in plan["slots"] if s["prompt_id"]]:
            raise Stop("Reissue keeps the prompt-ID ↔ slot mapping; this plan changes it. Use a new video/version.")
        frozen.rename(frozen.with_name(f"manifest.{datetime.now():%Y%m%d_%H%M%S}.json"))
    if frozen.exists():
        # Issued prompts are immutable: a re-run re-renders them, even if prompt_text has changed since.
        manifest=read_json(frozen)
        if manifest["plan_hash"]!=object_hash(plan):
            raise Stop("Manifest already issued for generation. Do not renumber prompts; use a new video/version "
                       "(or prompts --reissue when the user asked for new prompt text on the same slots).")
        rows=manifest["rows"]
    else:
        ids=[c["id"] for c in plan["source"]["characters"]]
        rows=[]
        from ..profile import pinned
        region=(pinned(v)[0] or {}).get("region_id") or "frozen"
        for sh in (s for s in plan["slots"] if s["prompt_id"]):
            i=sh["prompt_id"]; text=prompt_text(plan,sh,region)
            rows.append({"prompt_id":i,"title":sh["title"],"file":f"{i}.mp4","slot":sh["id"],"scene":sh["scene"],
                         "start_f":sh["start_f"],"end_f":sh["end_f"],"duration_s":(sh["end_f"]-sh["start_f"])/plan["fps"],
                         "dur_s":dur_s(sh["duration_s"]),
                         "hook_role":sh.get("hook_role","none"),"in_frame":" ".join(sh["characters"]),
                         "not_in_frame":" ".join(c for c in ids if c not in sh["characters"]),
                         "prompt_sha256":object_hash(text),"prompt":text})
        write_json(frozen,{"plan_hash":object_hash(plan),"rows":rows})
    if only:
        # Redo list (user 2026-11-05): the shots the user rejected on the timeline, same IDs, same issued text.
        unknown=sorted(set(only)-{r["prompt_id"] for r in rows})
        if unknown: raise Stop(f"No prompt with ID {unknown}")
        rows=[r for r in rows if r["prompt_id"] in set(only)]
    # One file for the user, as footage+AI (2026-11-24: no lock-assets.md, every prompt already carries the locks):
    # missing-prompt.txt (.txt since 2026-11-17: one block per prompt: label line shot_id | slot | dur_s +
    # one-paragraph prompt; shot_id = the file number to save as shots/<id>.mp4).
    fps,src=plan["fps"],plan["source"]
    by={s["id"]:s for s in plan["slots"]}; names={c["id"]:c["species"] for c in src["characters"]}
    table=[]
    for r in rows:
        sh=by.get(r["slot"],{}); cast=[names.get(c,c) for c in r.get("in_frame","").split()]
        sid=shot_id(v,r["prompt_id"])  # c3v6_9 (user 2026-11-10); core.numbered reads its trailing 9
        table.append({"shot_id":sid,"cluster":r["scene"],"tc_in":stamp(r["start_f"]/fps),
                      "tc_out":stamp(r["end_f"]/fps),"dur_s":r.get("dur_s") or dur_s(r["duration_s"]),"kind":"ai_generated",
                      "animal":", ".join(cast),"action":sh.get("action",""),
                      "environment":sh.get("location") or src["geography"],"time_of_day":"daylight",
                      "shot_size":shot_size(sh.get("camera")),"camera_angle":sh.get("camera",""),
                      "direction":sh.get("direction",""),"mo_ta":r.get("title") or "",
                      "search_keywords":" ".join(cast+["snow mountain wildlife",shot_size(sh.get("camera"))]).strip(),
                      "generation_prompt":r["prompt"],
                      "reason":f"save as shots/{sid}.mp4"+(f"; hook candidate ({r['hook_role']})"
                                                                      if r.get("hook_role","none")!="none" else "")})
    atomic_text(v/PROMPT_FILES[0],txt_text(table))
    if only: event(v,"WAITING_FOR_REDO",redo=sorted(only))
    else: event(v,"WAITING_FOR_SHOTS",prompt_count=len(rows))
    return {"prompts":len(rows),"path":str(v/PROMPT_FILES[0]),"save_folder":str(v/"shots")}


def assert_voice_media(video, plan):
    media=read_json(prod(video)/"voice_media.json")
    if len(media) != len(plan["voice"]):
        raise Stop("Voice media count changed; re-conform before touching Resolve")
    for m in media.values():
        if digest(m["path"]) != m["sha256"]:
            raise Stop(f"Voice changed after conform: {m['path']}")
    return media


def ingest(video):
    v=video_path(video)
    with lock(prod(v)/"files.lock"):
        plan=load_plan(v,conformed=True)
        manifest=read_json(prod(v)/"manifest.json")
        if manifest["plan_hash"] != object_hash(plan):
            raise Stop("Manifest and current plan differ")
        paths=numbered(v/"shots",".mp4",len(manifest["rows"]))
        media,errors,seen_hashes={},[],{}
        cached=read_json(prod(v)/"shot_media.json") if (prod(v)/"shot_media.json").exists() else {}
        reused=0
        for row in manifest["rows"]:
            i=row["prompt_id"]; path=paths[i]
            try:
                old=cached.get(str(i))
                if unchanged(path,old) and old.get("prompt_sha256")==row["prompt_sha256"]:
                    m={k:x for k,x in old.items() if k not in ("path","prompt_sha256")}; reused+=1
                else:
                    m=probe(path,decode=True)
                if not m["video"] or not m["audio"]:
                    raise Stop("Generated shot requires picture and natural sound for linked A1")
                if m["width"]*9 != m["height"]*16:
                    raise Stop("Expected 16:9 source; inspect/regenerate instead of stretching it")
                if m["duration"]+1/max(m["fps"],1) < row["duration_s"]:
                    raise Stop(f"Too short for {row['duration_s']:.3f}s slot")
                if m["sha256"] in seen_hashes:
                    raise Stop(f"Exact duplicate of prompt {seen_hashes[m['sha256']]}; verify generated download/file numbering")
                seen_hashes[m["sha256"]]=i
                media[str(i)]={"path":str(path),"prompt_sha256":row["prompt_sha256"],**m}
            except Stop as e:
                errors.append(f"{path.name}: {e}")
        if errors:
            raise Stop("Shot problems (no import performed):\n"+"\n".join(errors))
        old=read_json(prod(v)/"shot_qc.json") if (prod(v)/"shot_qc.json").exists() else {}
        qc={"plan_hash":object_hash(plan),"shots":{}}
        for i,m in media.items():
            before=old.get("shots",{}).get(i,{})
            same=before.get("sha256") == m["sha256"] and before.get("prompt_sha256") == m["prompt_sha256"]
            qc["shots"][i]=before if same else {"sha256":m["sha256"],"prompt_sha256":m["prompt_sha256"],
                "approved":False,"reviewer":"","notes":"","hook_ok":False,"hook_start_s":0,"evidence":[]}
        write_json(prod(v)/"shot_media.json",media)
        write_json(prod(v)/"shot_qc.json",qc)
        event(v,"READY_TO_ASSEMBLE",technical_pass=len(media))
        return {"technical_pass":len(media),"reused_unchanged":reused,"qc":str(prod(v)/"shot_qc.json"),
                "next":"assemble --apply (bin 1. Other_roll, V1/A1); the user reviews on the timeline."}


def sheets(video):
    from PIL import Image,ImageDraw
    v=video_path(video)
    media=read_json(prod(v)/"shot_media.json")
    slot={str(r["prompt_id"]):r["duration_s"] for r in read_json(prod(v)/"manifest.json")["rows"]}
    folder=prod(v)/"review"; folder.mkdir(exist_ok=True)
    results,cuts=[],{}
    qc=read_json(prod(v)/"shot_qc.json").get("shots",{}) if (prod(v)/"shot_qc.json").exists() else {}
    approved=[i for i in media if qc.get(i,{}).get("approved")]  # reviewed + unchanged (ingest resets changed files)
    for i,m in media.items():
        if i in approved: continue
        used=min(m["duration"],slot[i])  # body slots use source 0…slot; frames past it never reach the timeline
        # scdet prints to stderr, which run() discards; a hard cut inside the slot breaks "one coherent take"
        err=subprocess.run(["ffmpeg","-nostdin","-i",m["path"],"-t",f"{used:.3f}","-an","-vf","scdet=threshold=8,metadata=print",
                            "-f","null","-"],capture_output=True,text=True,errors="replace").stderr
        if hits:=[round(float(x),2) for x in re.findall(r"lavfi\.scd\.time: ([\d.]+)",err)]: cuts[i]=hits
        pieces=[]
        for k,ratio in enumerate((.05,.50,.97)):
            t=ratio*used; p=folder/f"{i}_{k}.jpg"
            run(["ffmpeg","-nostdin","-v","error","-y","-ss",f"{t:.4f}","-i",m["path"],
                 "-frames:v","1","-vf","scale=480:-2",p])
            with Image.open(p) as im:
                pieces.append(im.convert("RGB").copy())
        sheet=Image.new("RGB",(1440,max(p.height for p in pieces)+44),"#202020")
        for k,p in enumerate(pieces): sheet.paste(p,(480*k,44))
        ImageDraw.Draw(sheet).text((10,12),f"{i}.mp4 | used 0-{used:.1f}s | frames at 5%, 50%, 97% of slot | cuts {cuts.get(i,'none')} | prompt {i}",fill="white")
        out=folder/f"{i}_sheet.jpg"; sheet.save(out,quality=88)
        results.append(str(out))
    return {"sheets":results,"skipped_approved":len(approved),"cuts_inside_slot":cuts,"note":"Sampling cannot prove absence of motion/anatomy errors; watch uncertain/action clips before approval. Check slot ends for extra animals."}


def ingested_media(video):
    """User workflow 2026-11-05: the user reviews the shots on the timeline, so a per-shot approval is no gate for
    assemble. Still required: same plan, every ID ingested, each file unchanged since ingest."""
    plan=load_plan(video,conformed=True)
    media=read_json(prod(video)/"shot_media.json")
    qc=read_json(prod(video)/"shot_qc.json")
    if qc.get("plan_hash") != object_hash(plan): raise Stop("Stale ingest; run ingest again")
    wanted={str(s["prompt_id"]) for s in plan["slots"] if s["prompt_id"]}
    if set(media) != wanted or set(qc.get("shots",{})) != wanted: raise Stop("Incomplete media/QC IDs")
    for i,m in media.items():
        if digest(m["path"]) != m["sha256"]: raise Stop(f"Shot {i} changed since ingest; run ingest again")
    return plan,media,qc


def hook_ready(video,q):
    """A hook source is still viewed before use: hook_ok + reviewer, notes and evidence images under review/."""
    if not (q.get("hook_ok") and q.get("reviewer") and q.get("notes") and q.get("evidence")): return False
    root=prod(video).resolve()/"review"
    return all(Path(e).resolve().is_file() and Path(e).resolve().is_relative_to(root) for e in q["evidence"])


def hook(video):
    with lock(prod(video)/"files.lock"):
        return _hook(video)


ROLE_ORDER=("threat","vulnerability","pursuit","obstacle","unanswered")


def _hook(video):
    plan,media,qc=ingested_media(video)
    candidates=[s for s in plan["slots"] if s["prompt_id"] and s["phase"] == "story"
                and not s.get("spoiler",True) and s.get("hook_role","none") != "none"
                and hook_ready(video,qc["shots"][str(s["prompt_id"])])]
    return _hook_cuts(video,plan,media,qc,candidates,intro_rules(video,plan))


def intro_rules(video,plan):
    """Every 8p intro is 2–4 s cuts (user 2026-11-05); plans built before profiles (no rules) take the pinned
    profile's intro rules, so the old 5 × 6 s layout is gone."""
    return (plan.get("rules") or pinned_profile(video)).get("intro") or {}


def hook_window(plan):
    """(start_f, end_f) of the intro: the one HOOK slot, or the H001… slots of a plan built before profiles."""
    h=[s for s in plan["slots"] if s["phase"]=="hook"]
    return min(s["start_f"] for s in h),max(s["end_f"] for s in h)


def intro_gap_f(plan):
    """Frames of black between the intro cuts and story 1 (config [intro] gap_black_s; 0 = cuts tile the window)."""
    from .core import config
    return round(float(config().get("intro",{}).get("gap_black_s",0))*plan["fps"])


def _hook_cuts(video,plan,media,qc,candidates,intro):
    """v2 intro: cut_min–cut_max s cuts from reviewed, spoiler-free body sources, summing exactly to the hook window.
    One cut per source (no repeated range inside the intro); body slots are untouched. Retime is a cut property:
    source span = timeline duration × speed. QC per source: hook_start_s, optional hook_end_s (clean end),
    optional hook_speed (1.0, or inside selective_speed_range when the gait still looks natural).
    v2 pins (intro max_s, user 2026-12-13): the cut count follows the real hook length; >= 90 % of the cuts come from
    Story 1 (vtypes.intro_mix) along its arc after the opener; Story 2+ only fills what Story 1 cannot, as a motif
    match (a species of Story 1's sources), flagged for review. Pins without max_s keep every story + role order."""
    import math
    from ..vtypes import intro_mix
    fps=plan["fps"]
    window=dict(zip(("start_f","end_f"),hook_window(plan)))
    total=window["end_f"]-window["start_f"]-intro_gap_f(plan)  # the black before story 1 stays empty
    lo,hi=math.ceil(intro["cut_min_s"]*fps-1e-6),math.floor(intro["cut_max_s"]*fps+1e-6)
    s0,s1=intro.get("selective_speed_range",[1,1])
    legacy="max_s" not in intro
    pref=intro.get("preferred_cut_count") or [0,round(2*total/(lo+hi))]  # v2: mean-length cuts fill the real hook
    story={sc["id"]:sc.get("story",1) for sc in plan["scenes"]}
    species={c["id"]:c["species"] for c in plan["source"]["characters"]}
    pool,rejected=[],[]
    for s in candidates:
        i=str(s["prompt_id"]); m,q=media[i],qc["shots"][i]
        speed=float(q.get("hook_speed",intro.get("default_speed",1.0)))
        a=float(q.get("hook_start_s",0)); b=float(q.get("hook_end_s") or m["duration"])
        if not (speed==1.0 or s0<=speed<=s1):
            raise Stop(f"Shot {i}: hook_speed {speed} must be 1.0 or within {s0}–{s1}")
        if not (math.isfinite(a) and 0<=a<b<=m["duration"]+1/max(1,m["fps"])):
            raise Stop(f"Shot {i}: clean hook range {a}–{b}s is outside the {m['duration']:.3f}s source")
        cap=min(hi,math.floor((b-a)/speed*fps+1e-6))  # timeline frames this clean range can give at this speed
        if cap<lo:
            rejected.append(f"{i}.mp4 ({b-a:.2f}s clean at {speed}x)"); continue
        if s.get("hook_role") in ROLE_ORDER:
            pool.append(dict(slot=s,id=i,speed=speed,start=a,cap=cap,story=story[s["scene"]],
                             species={species[x] for x in s["characters"]}))
    pool.sort(key=lambda c:(-float(c["slot"].get("intensity",0)),c["slot"]["prompt_id"]))
    one=[c for c in pool if legacy or c["story"]==1]
    motif=set().union(*(c["species"] for c in one))
    other=[] if legacy else [c for c in pool if c["story"]!=1 and c["species"]&motif]
    missing=[r for r in ROLE_ORDER if not any(c["slot"]["hook_role"]==r for c in one)]
    def rr(cs):  # round-robin over roles so every role with a source is represented; a role may give several cuts
        p={r:[c for c in cs if c["slot"]["hook_role"]==r] for r in ROLE_ORDER}
        return [p[r][k] for k in range(max(map(len,p.values()))) for r in ROLE_ORDER if k<len(p[r])]
    order=rr(one)+rr(other)  # Story 1 first: Story 2+ only past its last source, while the mix holds
    top=len(order) if legacy else max(k for k in range(len(order)+1) if intro_mix([c["story"] for c in order[:k]])["ok"])
    n=min(top,pref[1],total//lo)
    while n<top and n<total//lo and sum(c["cap"] for c in order[:n])<total: n+=1
    chosen=order[:n]
    if n<math.ceil(total/hi) or sum(c["cap"] for c in chosen)<total:
        raise Stop(f"Intro needs {math.ceil(total/hi)}+ reviewed, spoiler-free sources whose clean ranges fill "
                   f"{total/fps:g}s in {intro['cut_min_s']:g}–{intro['cut_max_s']:g}s cuts; have {n}. "
                   f"Mark more hook_ok sources / longer clean ranges in shot_qc.json"
                   + ("" if legacy else f"; THIẾU Story 1: {len(one)} usable sources (>= 90 % of the cuts are Story 1; "
                      "never filled from Story 2+)")
                   + (f"; roles with no source: {', '.join(missing)}" if missing else "")
                   + (f"; too short: {', '.join(rejected)}" if rejected else ""))
    # ponytail: near-equal lengths (water-fill under each source's cap); hand-tune hook.json cut lengths if rhythm needs it
    for c in chosen: c["len"]=lo
    rest=total-n*lo
    while rest:
        for c in chosen:
            if rest and c["len"]<c["cap"]: c["len"]+=1; rest-=1
    # Story order: threat → vulnerability → pursuit → obstacle → unanswered (the cliffhanger lands last).
    chosen.sort(key=lambda c:(c["story"]!=1 and not legacy,ROLE_ORDER.index(c["slot"]["hook_role"]),c["slot"]["prompt_id"]))
    if not legacy:  # the opener stays; then Story 1's own order (cause → reaction → risk), its unanswered cuts last
        seq=chosen[:1]+sorted((c for c in chosen[1:] if c["story"]==1),
                              key=lambda c:(c["slot"]["hook_role"]=="unanswered",c["slot"]["prompt_id"]))
        for c in (c for c in chosen if c["story"]!=1):  # beside the first Story 1 cut of its species, never first / last
            k=next((i for i,x in enumerate(seq) if x["story"]==1 and x["species"]&c["species"]),len(seq)-1)
            seq.insert(max(1,min(k+1,len(seq)-1)),c)
            c["review"]=(f"Story {c['story']} motif ({', '.join(sorted(c['species']&motif))}), unnarrated: check it "
                         "matches the cuts beside it and does not read as the same individual / event")
        chosen=seq
    cuts,cursor=[],window["start_f"]
    for k,c in enumerate(chosen,1):
        m,f=media[c["id"]],c["len"]
        cuts.append({"cut":k,"start_f":cursor,"end_f":cursor+f,"source_prompt":int(c["id"]),"source_start_s":c["start"],
                     "source_span_s":round(f/fps*c["speed"],6),"speed":c["speed"],
                     "a1":"keep" if c["speed"]==1.0 else intro.get("retimed_a1","mute"),
                     "role":c["slot"]["hook_role"],"reason":qc["shots"][c["id"]]["notes"],"sha256":m["sha256"],
                     "story":c["story"],**({"review":c["review"]} if c.get("review") else {})})
        cursor+=f
    mix=None if legacy else intro_mix([c["story"] for c in chosen])["line"]
    result={"plan_hash":object_hash(plan),"cuts":cuts,"missing_roles":missing,"mix":mix,
            "intentional_reuse":"Each cut references a body shot; every body slot still appears in narrative order."}
    write_json(prod(video)/"hook.json",result)
    tc=lambda f:stamp(f/fps)
    atomic_text(video_path(video)/"hook_selection.md",f"# Hook {tc(window['start_f'])}–{tc(window['end_f'])} · {n} cuts\n\n"
        +(f"{mix}\n\n" if mix else "")+"\n".join(
        f"- {tc(x['start_f'])}–{tc(x['end_f'])} {x['source_prompt']}.mp4 at {x['source_start_s']:.3f}s × {x['speed']:g}"
        f" (A1 {x['a1']}): {x['role']}; {x['reason']}" + (f" — REVIEW: {x['review']}" if x.get("review") else "") for x in cuts)
        +(f"\n\nRoles with no source: {', '.join(missing)}" if missing else "")+"\n")
    event(video,"READY_TO_ASSEMBLE",hook_sources=[x["source_prompt"] for x in cuts])
    return {"cuts":len(cuts),"lengths_s":[round((x["end_f"]-x["start_f"])/fps,3) for x in cuts],
            "missing_roles":missing,"mix":mix,"review":[x["source_prompt"] for x in cuts if x.get("review")],
            "path":str(video_path(video)/"hook_selection.md")}


def subtitle_file(video,plan):
    def srt(f):
        ms=round(f*1000/plan["fps"])
        return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
    rows=[f"{v['id']}\n{srt(v['start_f'])} --> {srt(v['end_f'])}\n{v['vi']}\n" for v in plan["voice"]]
    p=video_path(video)/"subtitles_vi.srt"; atomic_text(p,"\n".join(rows))
    return p
