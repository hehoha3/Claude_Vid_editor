# Done: `/doc-edit done [<video> ...]` ("xong video")

Done = the video is finished: **A** render + **B** `SEO.md`, then the reply. Run at once, no question. A runs in Resolve
(`run_in_background`; several videos one after another); B needs no Resolve, Claude does it while A renders. Full-AI:
A = `references/full-ai.md` (`$E8 done --apply`), B as below. Project / channel / timeline: `.work/doc_edit/<video>/project.txt`.

    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/ledger.py done <video> [--ws <workspace>] [--project <name>] [--timeline <name>] [--licenses]

## A. Render (`ledger.py done`, all automatic)
1. Ledger: the clips of `channN_vidK` -> `.work/doc_edit/ledgers/<workspace>.json` (plan.py's reuse bans read it).
   Files not in the library index are named: say where (`dvr_cowork find`).
2. `<video>\audio_licenses.md` when missing (`--licenses` rewrites; alone `ledger.py licenses <video>`): one line per
   licensed audio file, unlicensed ones only counted. Envato licenses are per project: remind the user.
3. `<video>\shots\intro.mp4` -> `7. Open/vidK` + timeline `master_channN_vidK` (intro + nested `channN_vidK`, rebuilt
   when stale, never edited by hand) is rendered; no intro file -> `channN_vidK`.
4. The 4 black fades checked (`NOT SET` -> say so), subtitles off, preset "YouTube 1080 HEVC" -> `Done_<video>.mp4`.
5. Render check (ffprobe: video + audio, length = timeline frames / fps +-1 s), then one `duration:` line (timeline +
   render into the duration manifest vs the asked range, + the `NARRATION PACING` lines of A2 read back; an
   out-of-range exception or a pacing BLOCK = say it, never re-cut on your own; a :00 end is moved off by plan.py's END, silently). A passing existing file is kept ("render lại" = the
   user moves it first); a failing one -> `Done_<video>_bad[N].mp4` + the user's Remove-Item command, then rendered; a
   fresh render that fails stops that video.
Then `hide_logo.py --pending`; copies listed -> ask only "Bạn có muốn ghi đè các file trong folder _nologo lên các
file gốc của chúng không?"; "có" -> `hide_logo.py --overwrite-all`.

## B. SEO.md (3 titles, 1 description, tags)
Search reads title + description + tags, the click comes from the title: searched words first, a curiosity gap, never
a promise the film breaks (it kills watch time).
1. `$Y seo "<video>"` (`$Y` = `.venv/Scripts/python.exe -m dvr_cowork youtube`): film facts, title frame, trend digest.
   Under 10 videos -> again with `--query "<species> <prey>"`.
2. vidIQ (MCP, ~35 credits): `vidiq_keyword_research` (`<main species> documentary`, then the region seed; Spanish
   film `language` es) -> tag numbers; 5 candidate titles -> `vidiq_score_title` (`type` long) on each full title ->
   keep the 3 best. No credits / error -> footage types `$Y seo "<video>" --gemini` (Gemini writes the draft), full-AI
   Claude writes it; say "vidIQ không dùng được: Gemini".
3. Draft at the digest's `DRAFT ->` path, in the narrator's language (`LANGUAGE: es` -> Latin-American Spanish):
   `{"titles": [{"text": "", "vidiq": 0} x3 best first], "hook": "", "bullets": ["🐆 one per story"], "summary": "",
   "chapters": ["one per digest chapter"], "tags": [{"tag": "", "score": 0, "volume": 0, "competition": 0}], "hashtags": ["#A", "#B", "#C"]}`
   - Titles: main species in the first 4 words, 3 different angles, middle part <= 55 chars (code adds the frame); no
     species, kill, fight or superlative the film does not show. Gemini drafts: drop / reorder the false ones.
   - Hook (the 2 lines above "more"): sentence 1 the main keyword, sentence 2 the film's question.
   - Tags 25-30, lowercase: broad ones, every cast species + alias, low-competition vidIQ long-tail, fitting digest
     tags; never another channel's name or an absent animal.
4. `$Y seo "<video>" --write` -> `<video>\SEO.md` (description, AI disclosure, tags cut to 500 chars by code). `FLAG`
   -> fix the draft, write again.

Reply: licenses (count), `render:` line, `SEO.md` path + the 3 titles with vidIQ scores (one line why the first), tags
count, FLAG left, the overwrite question.
