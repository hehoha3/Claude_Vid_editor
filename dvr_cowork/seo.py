r"""YouTube SEO -> <video folder>\SEO.md, every video type (/doc-edit done writes it).

    .venv/Scripts/python.exe -m dvr_cowork youtube seo <video folder> [--query Q ...]   facts + trend digest (vidIQ path)
    .venv/Scripts/python.exe -m dvr_cowork youtube seo <video folder> --gemini          vidIQ not usable: Gemini draft
    .venv/Scripts/python.exe -m dvr_cowork youtube seo <video folder> --write           seo_draft.json -> SEO.md
    .venv/Scripts/python.exe -m dvr_cowork.seo --selftest

1. Trends (footage types: this module, facts from .work/doc_edit/<video>/spec.txt; full-AI: fullai.seo): the most
   viewed long videos of 90 days for 3 queries (YouTube Data API search bucket, shared research cache 7 days) -> title
   patterns, view-weighted words, frequent tags. No transcript is read.
2. Draft .work/doc_edit/<video>/seo_draft.json (user 2026-11-26: vidIQ first, Gemini when vidIQ has no credits):
   vidIQ path = Claude writes it from the digest + vidIQ keyword_research / score_title numbers; --gemini = one
   Gemini call (gemini-assist bridge, JSON, 5 title candidates, the first 3 used). Shape:
   {"titles": ["" or {"text": "", "vidiq": 0}, ... first 3 used], "hook": "", "bullets": [""], "summary": "",
    "chapters": [""], "tags": ["" or {"tag": "", "score": 0, "volume": 0, "competition": 0}], "hashtags": [""]}
3. --write: titles framed (footage: WILD <REGION> | <middle> | Wildlife Documentary), description built by code
   (chapter times from the spec, fixed AI disclosure, subscribe line, hashtags), tags cut to 500 chars, FLAG lines
   (animal not in the cast, URL, < 3 chapters) -> <video>\SEO.md.
"""
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

from .timecode import parse_clock as secs
from .vtypes import region_id

ROOT = Path(__file__).resolve().parents[1]  # not .config: tests run this file as a script for --selftest
CACHE_DAYS, DAYS_BACK = 7, 90
STOP = set("a an the of and or in on at to for with from by is are was be it its this that how why what who when "
           "where vs x into out up as their they them his her he she you your we our i my me one two not no can "
           "do does did will just most more full documentary hd 4k".split())
# ponytail: fixed list, catches the usual big names only; Claude still reads the 3 titles against the film
ANIMALS = set("jaguar lion lioness tiger leopard cheetah puma cougar hyena wolf wolves bear crocodile croc caiman "
              "alligator anaconda python cobra snake shark orca eagle hawk elephant hippo rhino buffalo gorilla "
              "chimp chimpanzee monkey piranha otter dolphin boto zebra wildebeest giraffe deer capybara sloth "
              "harpy tapir turtle frog".split())
DISCLOSURE = ("This film combines real wildlife footage with AI-generated imagery. The scenes are based on documented "
              "animal behaviour; some encounters are dramatized reconstructions and were not filmed as one event.")
# Spanish-narrated films (narration_lang = es, user 2026-11-17): every text the viewer reads is Spanish
TEXT = {"en": {"chapters": "Chapters", "about": "About this film", "part": "Part", "disclosure": DISCLOSURE,
               "subscribe": "Subscribe to {} for more stories from the wild."},
        "es": {"chapters": "Capítulos", "about": "Sobre esta película", "part": "Parte",
               "disclosure": ("Esta película combina imágenes reales de vida salvaje con imágenes generadas por IA. "
                              "Las escenas se basan en comportamientos animales documentados; algunos encuentros son "
                              "reconstrucciones dramatizadas y no se filmaron como un solo evento."),
               "subscribe": "Suscríbete a {} para ver más historias de la vida salvaje."}}
REGION_ES = {"africa": "ÁFRICA", "amazon": "AMAZONÍA", "frozen": "INVIERNO"}  # "<REGIÓN> SALVAJE | ..."


def clock(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def work_dir(vdir):
    from .videokey import video_key
    return ROOT / ".work" / "doc_edit" / video_key(vdir)


def channel_name(vdir):
    """D:\\Chann_2_UntamedEmpire\\<video> -> 'Untamed Empire' (the folder `youtube login` named), '' when unnamed."""
    m = re.search(r"(?i)\bchann_\d+_([^\\/]+)", str(vdir))
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", m[1]) if m else ""


def film_facts(spec_text):
    """spec.txt -> {film, region, species[], chapters[(seconds, bible text)]} (chapter 0 = cold open at 0)."""
    f = {"film": "", "region": "amazon", "species": [], "chapters": [(0, "cold open / intro")]}
    for line in spec_text.splitlines():
        if m := re.match(r"# FILM (.*)", line):
            f["film"] = m[1].strip()
        elif m := re.match(r"# REGION (\w+)", line):
            f["region"] = region_id(m[1]) or m[1].lower()  # himalaya = frozen (user 2026-11-12)
        elif m := re.match(r"# BIBLE \d+ (\d+:\d+)-\S+ (.*)", line):
            f["chapters"].append((secs(m[1]), m[2].strip()[:300]))
        elif m := re.match(r"# CAST \[\w+\] sp=([\w,]+)", line):
            sp = m[1].split(",")[0].replace("_", " ")
            if sp not in f["species"]:
                f["species"].append(sp)
    f["chapters"] = [c for i, c in enumerate(f["chapters"]) if i == 0 or c[0] > 0]  # a story at 00:00 replaces intro
    return f


def spec_facts(vdir):
    p = work_dir(vdir) / "spec.txt"
    if not p.exists():
        sys.exit(f"seo: {p} not found")
    return film_facts(p.read_text("utf-8"))


def queries(f):
    region = {"africa": "african savanna", "frozen": "snow mountain arctic"}.get(f["region"], f["region"])
    # "<species> wildlife": a bare "eagle documentary" pulled talk-show clips (2026-11-26)
    return [f"{region} wildlife documentary"] + [f"{sp} wildlife documentary" for sp in f["species"][:2]]


def youtube_client(vdir):
    """Read-only API client on the video's channel token, else any saved token (search needs no channel)."""
    from googleapiclient.discovery import build
    from . import youtube
    cid = youtube.channel_of(vdir)
    for p in ([youtube.TOKENS / f"{cid}.json"] if cid else []) + sorted(youtube.TOKENS.glob("*.json")):
        if p.exists() and (creds := youtube.saved(p)):
            return build("youtube", "v3", credentials=creds, cache_discovery=False)
    sys.exit("seo: no valid YouTube token: run `python -m dvr_cowork youtube login --key Chann_N` once")


def search(yt, q, lang="en"):
    """Most viewed long videos of the last DAYS_BACK days for q -> ([{title, views, days, tags}], API requests);
    the shared research cache + quota ledger (dvr_cowork.youtube_research), reused CACHE_DAYS."""
    from .youtube_research.engine import search_rows
    return search_rows(yt, q, days=DAYS_BACK, duration="long", lang=lang, n=25, max_age_h=CACHE_DAYS * 24)


def trend_digest(videos, top=30, per_day=None):
    """Text for Claude: the most viewed titles (per day only with YouTube metrics approval), title patterns, weighted
    words, frequent tags."""
    if per_day is None:
        from .youtube_research.engine import metrics_ok
        per_day = metrics_ok()  # views/day = a derived metric (YouTube API policies III.E.4.h)
    seen, vids = set(), []
    for v in sorted(videos, key=lambda v: -v["views"] / v["days"] if per_day else -v["views"]):
        if v["title"] not in seen:
            seen.add(v["title"])
            vids.append(v)
    vids = vids[:top]
    if not vids:
        return "NO TREND DATA"
    n = len(vids)
    words, tags = Counter(), Counter()
    for v in vids:
        w = math.log10(v["views"] + 10)
        for t in set(re.findall(r"[a-z']+", v["title"].lower())) - STOP:
            if len(t) > 2:
                words[t] += w
        tags.update({t.lower().strip() for t in v["tags"]})
    pat = {"has |": lambda t: "|" in t, "has :": lambda t: ":" in t,
           "question (?, why, how, what)": lambda t: "?" in t or re.match(r"(?i)(why|how|what|who)\b", t),
           "number": lambda t: re.search(r"\d", t), "ALL CAPS first word": lambda t: t.split()[0].isupper(),
           "vs": lambda t: re.search(r"(?i)\bvs\.?\b", t)}
    lines = [f"TOP {n} BY VIEWS/DAY (views/day | views | title):" if per_day else f"TOP {n} BY VIEWS (views | title):"]
    lines += [(f"{v['views'] // v['days']} | " if per_day else "") + f"{v['views']} | {v['title']}" for v in vids[:15]]
    lines.append(f"TITLE PATTERNS (of {n}): " + ", ".join(f"{k} {sum(bool(f(v['title'])) for v in vids)}"
                                                         for k, f in pat.items())
                 + f", avg length {sum(len(v['title']) for v in vids) // n} chars")
    lines.append("WORDS WEIGHTED BY VIEWS: " + ", ".join(w for w, _ in words.most_common(25)))
    lines.append("FREQUENT TAGS: " + ", ".join(t for t, _ in tags.most_common(30)))
    return "\n".join(lines)


TASK = """Write YouTube metadata for the film in film.txt, using the trends in trend.txt. English.
Hard rules: only species, places and events in film.txt; never promise a kill, fight or outcome film.txt does not have; no URLs; no emoji in titles.
titles: exactly 5 candidates, the most trending you can make (closest to the top trend titles' words, main species in the first 4 words), most clicks first, 5 different angles.
 Write ONLY the middle part, <= 55 chars, no "|", no "Wild ..." and no "Documentary": code wraps it as "WILD <REGION> | <middle> | Wildlife Documentary".
 Middle part examples: "Lion vs Hyena: The Pups Are Still Waiting", "Who Hunts the River's Deadliest Predators?".
hook: 2-3 sentences that open the description, the main search keyword in sentence 1. bullets: one line per story, emoji first. summary: 2-3 sentences.
chapters: a short name per chapter index of film.txt (same count, same order).
tags: 25-30 search phrases (trend tags that fit + species + place), lowercase. hashtags: exactly 3, CamelCase with #.
JSON: {"titles":["","","","",""],"hook":"","bullets":[""],"summary":"","chapters":[""],"tags":[""],"hashtags":[""]}"""


def task_text(lang="en"):
    if lang == "en":
        return TASK
    frame = 'no "Wild ..." and no "Documentary": code wraps it as "WILD <REGION> | <middle> | Wildlife Documentary".'
    assert frame in TASK
    return (TASK.replace("English.", "Neutral Latin-American Spanish: every text field, tags and hashtags included.")
            .replace(frame, 'no "... Salvaje" and no "Documental": code wraps it as '
                            '"<REGIÓN> SALVAJE | <middle> | Documental de Vida Salvaje".')
            .replace("Middle part examples:", "Middle part examples (yours in Spanish):"))


def ask_gemini(gdir, film_txt, trend_txt, lang="en"):
    from dvr_cowork.gemini import ask
    gdir.mkdir(parents=True, exist_ok=True)
    (gdir / "film.txt").write_text(film_txt, "utf-8")
    (gdir / "trend.txt").write_text(trend_txt, "utf-8")
    text, stats = ask(task_text(lang), [gdir / "film.txt", gdir / "trend.txt"], json_out=True)
    g = json.loads(text)
    g = g[0] if isinstance(g, list) and g else g  # flash-lite sometimes wraps the object in a list (2026-11-01)
    if not isinstance(g, dict) or not isinstance(g.get("titles"), list) or len(g["titles"]) < 3:
        sys.exit(f"seo: Gemini answer is not the asked JSON ({text[:120]!r}); run again or write seo_draft.json")
    return g, stats


def trends(vdir, qs=None):
    """-> (facts, lang, film.txt text, trend digest, queries, API requests)."""
    f = spec_facts(vdir)
    from .timestamps import narration_lang
    lang = narration_lang(vdir)
    yt = youtube_client(vdir)
    qs = qs or queries(f)
    videos, units = [], 0
    for q in qs:
        vs, u = search(yt, q, lang)
        videos += vs
        units += u
    film = "\n".join([f"FILM: {f['film']}", f"REGION: {f['region']}", "CAST: " + ", ".join(f["species"]),
                      f"CHAPTERS ({len(f['chapters'])}):"] + [f"{i} {clock(s)} {t}" for i, (s, t) in enumerate(f["chapters"])])
    return f, lang, film, trend_digest(videos), qs, units


def research(vdir, qs=None):
    """vidIQ path (default, user 2026-11-26): film facts + trend digest for Claude, who adds vidIQ numbers and writes
    seo_draft.json (~1k tokens). vidIQ out of credits / down -> gemini_draft instead."""
    vdir = Path(vdir)
    f, lang, film, digest, qs, units = trends(vdir, qs)
    frame = ("<REGIÓN> SALVAJE | <middle> | Documental de Vida Salvaje" if lang == "es"
             else "WILD <REGION> | <middle> | Wildlife Documentary")
    return "\n".join(
        ([f"LANGUAGE: es - every text of seo_draft.json in neutral Latin-American Spanish, tags + hashtags included"]
         if lang == "es" else [])
        + [film, f"TITLE FRAME (code adds it): {frame}; middle part <= 55 chars, no '|'",
           f"QUERIES: {'; '.join(qs)} ({units} API requests; 0 = cached {CACHE_DAYS} days)", "", digest,
           "", f"DRAFT -> {work_dir(vdir) / 'seo_draft.json'}, then: youtube seo \"{vdir}\" --write",
           f"vidIQ not usable -> youtube seo \"{vdir}\" --gemini"])


def gemini_draft(vdir, qs=None):
    """Fallback when vidIQ is out of credits / down (user 2026-11-26): one Gemini call -> seo_draft.json (5 title
    candidates, first 3 used; old draft -> seo_draft_prev.json). Claude checks the titles against the film after."""
    vdir = Path(vdir)
    draft = work_dir(vdir) / "seo_draft.json"
    f, lang, film, digest, qs, units = trends(vdir, qs)
    gdir = ROOT / ".work" / "gemini" / vdir.name
    g, stats = ask_gemini(gdir, film, digest, lang)
    if draft.exists():
        draft.replace(draft.with_name("seo_draft_prev.json"))
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text(json.dumps(g, ensure_ascii=False, indent=2), "utf-8")
    return "\n".join([f"seo {vdir.name} ({lang}): Gemini draft, {units} API requests (0 = cached), in {stats.get('in', 0)} "
                      f"out {stats.get('out', 0) + stats.get('thoughts', 0)} tokens -> {draft}"]
                     + [f"  title {i}. {t}" for i, t in enumerate(g["titles"], 1)]
                     + [f"  tags {len(g.get('tags', []))}", f"  next: reorder titles if needed, youtube seo \"{vdir}\" --write"])


def tag_budget(tags, limit=500):
    """Unique tags in order, cut where YouTube's 500-char count (quotes around tags with spaces, commas) would pass."""
    out, used = [], 0
    for t in dict.fromkeys(t.strip().lower() for t in tags if t.strip()):
        n = len(t) + (2 if " " in t else 0) + (1 if out else 0)
        if used + n > limit:
            break
        out.append(t)
        used += n
    return out


def full_title(mid, region, lang="en"):
    """The user's format (2026-10-31): WILD <REGION> | <middle> | Wildlife Documentary (es: <REGIÓN> SALVAJE | <middle> |
    Documental de Vida Salvaje); a frame already written is dropped first."""
    parts = [p.strip() for p in mid.split("|")]
    frame = r"(?i)wild \w+|(wildlife )?documentary|.+ salvaje|documental.*"
    mid = " ".join(p for p in parts if p and not (len(parts) > 1 and re.fullmatch(frame, p)))
    if lang == "es":
        return f"{REGION_ES.get(region, region.upper())} SALVAJE | {mid} | Documental de Vida Salvaje"[:100]
    return f"WILD {region.upper()} | {mid} | Wildlife Documentary"[:100]


def _text(x, key):
    return (x.get(key) or "") if isinstance(x, dict) else x


def write_md(vdir, titles, desc, tags, flags, lang):
    """-> <video>\\SEO.md. titles / tags: str or dicts carrying the vidIQ numbers."""
    keep = tag_budget([_text(t, "tag") for t in tags])
    if len(keep) < len({_text(t, "tag").strip().lower() for t in tags if _text(t, "tag").strip()}):
        flags.append(f"tags trimmed to {len(keep)} (500-char limit)")
    rows = {_text(t, "tag").strip().lower(): t for t in tags if isinstance(t, dict)}
    cols = list(dict.fromkeys(k for t in rows.values() for k in t if k != "tag"))
    chars = len(",".join(f'"{t}"' if " " in t else t for t in keep))  # YouTube's count, as tag_budget
    md = [f"# SEO {Path(vdir).name}", "",
          f"Ngôn ngữ: {lang} · Category: Pets & Animals · Altered or synthetic content: Yes", "",
          "## Titles (tốt nhất trước)", ""]
    md += [f"{i}. {_text(t, 'text')}" + (f"  (vidIQ {t['vidiq']})" if isinstance(t, dict) and t.get("vidiq") is not None
                                          else "") for i, t in enumerate(titles, 1)]
    md += ["", "## Description", "", "```", desc, "```", "", f"## Tags ({len(keep)} tags, {chars}/500 ký tự)", "",
           "```", ", ".join(keep), "```"]
    if cols:
        md += ["", "| tag | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
        md += [f"| {t} | " + " | ".join(str(rows[t].get(c, "")) for c in cols) + " |" for t in keep if t in rows]
    if flags:
        md += ["", "## FLAG", ""] + [f"- {x}" for x in flags]
    out = Path(vdir) / "SEO.md"  # derived from seo_draft.json: rewritten in place
    out.write_text("\n".join(md) + "\n", "utf-8")
    return out


def build(d, f, channel, lang="en"):
    """Claude's draft + spec facts -> (titles, description, tags, flags)."""
    flags, tx = [], TEXT[lang]
    titles = [{"text": full_title(_text(t, "text"), f["region"], lang),
               "vidiq": t.get("vidiq") if isinstance(t, dict) else None} for t in d["titles"][:3]]
    names = d.get("chapters", [])
    if len(names) != len(f["chapters"]):
        flags.append(f"chapter names {len(names)} != {len(f['chapters'])} chapters: generic names used for the rest")
    chap = [f"{clock(s)} {names[i] if i < len(names) else tx['part'] + f' {i}'}" for i, (s, _) in enumerate(f["chapters"])]
    if len(chap) < 3:
        flags.append("fewer than 3 chapters: YouTube shows none")
    body = [d["hook"], "\n".join(d.get("bullets", [])), d.get("summary", "")]
    desc = "\n\n".join(x for x in [titles[0]["text"], *body, tx["chapters"] + "\n" + "\n".join(chap),
                                   tx["about"] + "\n" + tx["disclosure"], tx["subscribe"].format(channel) if channel else "",
                                   " ".join(h for h in d.get("hashtags", [])[:3] if re.fullmatch(r"#\w+", h))] if x)
    if "http" in desc:
        flags.append("description has a URL: remove it")
    cast = " ".join(f["species"]).lower()
    for t in titles:
        if extra := {w for w in re.findall(r"[a-z]+", t["text"].lower()) if w in ANIMALS  # wolves / wolf, bears / bear
                     and not {w, w[:-1], re.sub(r"ves$", "f", w)} & set(cast.split())}:
            flags.append(f"title '{t['text']}' names {', '.join(sorted(extra))}: not in the cast")
    return titles, desc[:5000], d["tags"], flags


def assemble(vdir, d=None):
    """seo_draft.json -> <video>\\SEO.md; returns the titles and FLAG lines."""
    vdir = Path(vdir)
    draft = work_dir(vdir) / "seo_draft.json"
    d = d or json.loads(draft.read_text("utf-8"))
    if len(d.get("titles", [])) < 3 or not d.get("hook") or not d.get("tags"):
        sys.exit(f"seo: {draft.name} needs 3+ titles (the first 3 are used), a hook and tags")
    from .timestamps import narration_lang
    lang = narration_lang(vdir)
    titles, desc, tags, flags = build(d, spec_facts(vdir), channel_name(vdir), lang)
    out = write_md(vdir, titles, desc, tags, flags, lang)
    return "\n".join([f"seo: {out}"] + [f"  {i}. {t['text']}" for i, t in enumerate(titles, 1)]
                     + [f"  FLAG {x}" for x in flags])


def selftest():
    import tempfile
    spec = ("# REGION amazon\n# INTRO 01:34.50\n# FILM question: where does each animal stand?\n"
            "# BIBLE 1 01:34-08:03 channel bank, jaguar\n# BIBLE 2 08:03-21:03 drowned forest, boto\n"
            "# CAST [JG] sp=jaguar\n# CAST [JS] sp=jaguar out=kill\n# CAST [BT] sp=pink_river_dolphin,boto\n")
    f = film_facts(spec)
    assert f["species"] == ["jaguar", "pink river dolphin"] and f["region"] == "amazon", f
    assert [s for s, _ in f["chapters"]] == [0, 94, 483], f["chapters"]
    assert queries(f) == ["amazon wildlife documentary", "jaguar wildlife documentary",
                          "pink river dolphin wildlife documentary"]
    assert clock(94) == "01:34" and clock(3725) == "1:02:05"
    assert channel_name(r"D:\Chann_2_UntamedEmpire\fa_es_africa_241126_1") == "Untamed Empire"
    assert channel_name(r"D:\Other\v") == ""
    vids = [{"title": "WILD AMAZON | Why Jaguars Climb", "views": 900000, "days": 30, "tags": ["Jaguar", "amazon"]},
            {"title": "Jaguar vs Caiman: 5 Hunts", "views": 50000, "days": 10, "tags": ["jaguar"]},
            {"title": "WILD AMAZON | Why Jaguars Climb", "views": 900000, "days": 30, "tags": []}]
    d = trend_digest(vids, per_day=True)
    assert trend_digest(vids, per_day=False).startswith("TOP 2 BY VIEWS (views | title):\n900000 | WILD AMAZON")
    assert d.startswith("TOP 2") and "30000 | 900000 | WILD AMAZON" in d and "jaguar" in d.split("TAGS: ")[1], d
    assert "has | 1" in d and "vs 1" in d and "ALL CAPS first word 1" in d, d
    assert trend_digest([]) == "NO TREND DATA"
    t = tag_budget(["A b", "a b", "x" * 495, "c"])
    assert t == ["a b"], t  # duplicate dropped; "a b" = 5 + comma + 495 = 501 > 500 -> cut there
    assert full_title("WILD AMAZON | Who Hunts? | Wildlife Documentary", "amazon") == \
        full_title("Who Hunts?", "amazon") == "WILD AMAZON | Who Hunts? | Wildlife Documentary"
    g = {"titles": [{"text": "Why the Jaguar Climbs", "vidiq": 71}, "The Lion Waits", "Where the River Goes"],
         "hook": "H.", "bullets": ["🐆 jaguar"], "summary": "S.", "chapters": ["Cold open", "The bank", "The forest"],
         "tags": [{"tag": "Jaguar", "score": 80, "volume": 12000}, "amazon"], "hashtags": ["#WildAmazon", "bad tag", "#Jaguar"]}
    titles, desc, tags, flags = build(g, f, "Shadow Canopy")
    assert titles[0] == {"text": "WILD AMAZON | Why the Jaguar Climbs | Wildlife Documentary", "vidiq": 71}, titles
    assert "00:00 Cold open\n01:34 The bank\n08:03 The forest" in desc, desc
    assert desc.endswith("#WildAmazon #Jaguar") and "Shadow Canopy" in desc
    assert flags == ["title 'WILD AMAZON | The Lion Waits | Wildlife Documentary' names lion: not in the cast"], flags
    wf = build(dict(g, titles=["Wolves vs Bears"] * 3), dict(f, species=["wolf", "bear"]), "")[3]
    assert not [x for x in wf if "not in the cast" in x], wf  # plurals of cast animals (2026-12-10: "Wolves vs Bear")
    with tempfile.TemporaryDirectory() as tmp:
        out = write_md(tmp, titles, desc, tags, flags, "en")
        md = out.read_text("utf-8")
        assert "1. WILD AMAZON | Why the Jaguar Climbs | Wildlife Documentary  (vidIQ 71)\n2. WILD AMAZON | The Lion" in md
        assert "```\njaguar, amazon\n```" in md and "| tag | score | volume |\n|---|---|---|\n| jaguar | 80 | 12000 |" in md, md
        assert "## FLAG\n\n- title 'WILD AMAZON | The Lion Waits" in md
        write_md(tmp, titles, desc, ["x" * 499, "y"], [], "en")
        assert not (Path(tmp) / "SEO_prev.md").exists()  # video folder stays clean
        assert "- tags trimmed to 1 (500-char limit)" in out.read_text("utf-8")
    es = dict(g, titles=["AMAZONÍA SALVAJE | ¿Por qué trepa el jaguar? | Documental", "El río salvaje", "x"])
    titles, desc, _, _ = build(es, f, "Shadow Canopy", "es")
    assert titles[0]["text"] == "AMAZONÍA SALVAJE | ¿Por qué trepa el jaguar? | Documental de Vida Salvaje", titles
    assert titles[1]["text"].startswith("AMAZONÍA SALVAJE | El río salvaje |"), titles  # no frame cut
    assert "Capítulos\n00:00 Cold open" in desc and "Suscríbete a Shadow Canopy" in desc
    assert "imágenes generadas por IA" in desc
    assert "Spanish" in task_text("es") and "Documental de Vida Salvaje" in task_text("es") and task_text() == TASK
    print("selftest ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--selftest" in sys.argv[1:]:
        selftest()
    else:
        sys.exit(__doc__)
