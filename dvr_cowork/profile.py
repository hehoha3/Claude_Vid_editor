"""Video-type router: profile registry, type from the folder name, phase context.

`python -m dvr_cowork profile detect|context|stories|list ...` from the workspace root. Prints short JSON; never
touches Resolve, media, narration or plans. Engines are looked up in ENGINES (never a command taken from JSON).
Types (user 2026-12-15): the folder prefix f_ / fa_ (dvr_cowork.vtypes); profile id = type id (footage, footage_ai).
Folders without a prefix are legacy: their 1h files say footage_ai_long. Full-AI (a_, its pins) was removed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

from . import vtypes
from .config import ROOT
from .core import Stop, read_json, video_path
from .videokey import channel_of as channel

PROFILES = ROOT / "config" / "profiles"
ALIASES = {**vtypes.TYPE_ALIASES, "ocean": "ocean_long"}
# Legacy profiles (names without prefix) -> their type.
LEGACY_TYPE = {"footage_ai_long": "footage_ai", "ocean_long": "footage_ai"}
# engine_id -> how the agent runs it. Python owns this table; profiles only name an engine_id.
ENGINES = {"footage_long": ".venv/Scripts/python.exe -m dvr_cowork"}


def type_of(pid):
    return LEGACY_TYPE.get(pid, pid)


PHASES = ("author", "voice", "prompts", "ingest", "intro", "sound", "done", "recovery", "edit")
# Legacy traces of the 1h engine in a video folder without a prefix.
LONG = ("plan.md", "missing_prompts.txt", "audios/four_files.src.md")
# 1h names are <Title>_Screenplay_EN.md...
LONG_GLOBS = ("audios/*_Timestamp_EN_VI*.md", "audios/*_Screenplay_EN*.md", "audios/*_Visual_Edit_Plan*.md")


def profile_id(name):
    key = str(name).strip()
    return ALIASES.get(key.lower(), key)


def load(name, version=None, allow_disabled=False):
    pid = profile_id(name)
    files = {int(m[1]): p for p in PROFILES.glob(f"{pid}.v*.json") if (m := re.fullmatch(rf"{re.escape(pid)}\.v(\d+)\.json", p.name))}
    if not files:
        raise Stop(f"Unknown profile {name!r}; known: {', '.join(sorted(known()))} (aliases: {', '.join(ALIASES)})")
    v = int(version) if version is not None else max(files)
    if v not in files:
        raise Stop(f"{pid} has no version {v}; have {sorted(files)}")
    p = read_json(files[v])
    check(p, pid, v)
    if not p["enabled"] and not allow_disabled:
        raise Stop(f"Profile {pid} v{v} is disabled (reserved, no engine yet): " + ", ".join(p.get("missing_before_enable", [])))
    return p


def known():
    return {re.sub(r"\.v\d+$", "", p.stem) for p in PROFILES.glob("*.v*.json")}


def check(p, pid, version):
    """The checkable part of a profile; the story/prompt craft lives in the referenced Markdown."""
    bad = []
    if p.get("schema_version") != 1: bad.append("schema_version must be 1")
    if p.get("profile_id") != pid or p.get("profile_version") != version: bad.append("profile_id/version differ from file name")
    if not isinstance(p.get("enabled"), bool): bad.append("enabled must be true/false")
    if p.get("enabled") and p.get("engine_id") not in ENGINES: bad.append(f"engine_id {p.get('engine_id')!r} not in registry")
    for phase, refs in p.get("refs", {}).items():
        if phase not in PHASES: bad.append(f"unknown ref phase {phase}")
        bad += [f"missing ref {r}" for r in refs if not (ROOT / r).is_file()]
    if bad:
        raise Stop(f"Profile {pid} v{version} invalid: " + "; ".join(bad))


def detect(video):
    """{type, profile, engine, region, channel, ...}: the folder prefix f_ / fa_, else (legacy names) the 1h files in
    the folder, else an ask (never guessed)."""
    v = video_path(video)
    named = vtypes.parse(v)
    if named and named["type"]:
        t = named["type"]
        p = load(t)
        return {"video": str(v), "source": "name", "type": t, "style": named["style"], "profile": t, "version": p["profile_version"],
                "engine": ENGINES[p["engine_id"]], "region": named["region"], "channel": channel(v)}
    found = [t for t in LONG if (v / t).exists()] + [g for g in LONG_GLOBS if any(v.glob(g))]
    if not found:  # CLAUDE.md rule 9: never guess a type
        return {"video": str(v), "source": "unknown", "type": None, "profile": None, "channel": channel(v),
                "ask": "No f_ / fa_ prefix and no engine files: ask footage / footage+AI"}
    pid = "footage_ai_long"
    region = (named or {}).get("region") or vtypes.region_id(v.name.split("_")[0])  # old congo_* = amazon, himalaya = frozen
    return {"video": str(v), "source": "legacy-trace", "type": type_of(pid), "style": 1, "profile": pid, "version": 1,
            "engine": ENGINES[load(pid, 1)["engine_id"]], "region": region, "channel": channel(v), "traces": found}


CRAFT = {1: ".claude/skills/create-doc-mov/references/storycraft.md", 2: ".claude/skills/create-doc-mov/references/docs-craft.md"}


def context(video, phase):
    """Short pack for one phase: type, scope, the refs to read (once per task)."""
    if phase not in PHASES:
        raise Stop(f"phase must be one of {PHASES}")
    info = detect(video)
    if not info["profile"]:
        raise Stop(info["ask"])
    pack = {k: info[k] for k in ("type", "style", "profile", "version", "engine", "region", "channel") if k in info}
    pack["ai_max"] = vtypes.AI_MAX[info["type"]]
    if phase == "author":  # how it is told = the style's one craft file
        pack["craft"] = CRAFT[info["style"]]
    pack["gens"] = list(vtypes.gens_of(None if info["source"] == "legacy-trace" else video))
    refs = load(info["profile"]).get("refs", {})
    pack["refs"] = refs.get(phase) or refs.get("edit", [])
    pack["stage"] = "run: .venv/Scripts/python.exe -m dvr_cowork.jobs status"
    return pack


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"): s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="dvr_cowork profile")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("detect").add_argument("video")
    q = sub.add_parser("context"); q.add_argument("video"); q.add_argument("--phase", required=True)
    sub.add_parser("list")
    q = sub.add_parser("stories", help="story count + minutes per story for a runtime (vtypes)")
    q.add_argument("--minutes", type=float, required=True); q.add_argument("--n", type=int)
    q.add_argument("--exact", action="store_true", help="the user's exact runtime: no aim above the nominal")
    q.add_argument("--type", help="f1 | f2 | fa1 | fa2 (the digit = style: intro + story math); no digit = 1; anything else = STOP")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "detect": out = detect(a.video)
        elif a.cmd == "stories": out = vtypes.stories(a.minutes, a.n, a.exact, a.type)
        elif a.cmd == "context": out = context(a.video, a.phase)
        else:
            out = []
            for pid in sorted(known()):
                p = load(pid, allow_disabled=True)
                out.append({"profile": pid, "version": p["profile_version"], "label": p.get("label"), "enabled": p["enabled"]})
        print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
        return 0
    except (Stop, OSError, ValueError, KeyError) as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
