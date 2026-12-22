# Docs craft: style 2 films (f2, fa2)

A style 2 film is a documentary: it introduces, explains and shows something real with evidence. Viewers stay because they keep
discovering things, not because an outcome is held back. In the source, scene `k.x` = chapter k ("story k" in the code).
"Ecological and editorial gates" in storycraft.md also apply.

## Subject: vary it
META `subject:` = what the film is about; each chapter's `topic: <kind> -- <what it tells>` = what that chapter is about.

| Kind | The film or chapter tells | Material it needs |
|---|---|---|
| place | a land and how it works: terrain, water, seasons, who lives where | wides, aerials, light and weather, many species |
| animal | one species: body, senses, day, family, range, what it needs | many clips of that species, close and wide |
| issue | a problem: what is happening, causes, who is affected, what is tried, what is uncertain | the place, the species affected, signs of change |
| behaviour | one behaviour and its reasons: migration, calls, tool use, parental care | the behaviour itself, several examples |
| process | a natural cycle: rain, fire, flood, decay, seed dispersal | stages in order |
| relationship | how species depend on, use or avoid each other | both species, ideally in one frame |
| event | something that really happened: a drought, a recovery, a crossing season | place and species of the event, labelled illustrative |
| discovery | how people found something out | the behaviour or place studied |
| comparison | two species, places or strategies side by side | matching shots of both |

- Choose the kind from the topic and the library, not from habit. The three options of one request use three different kinds
  unless the user named one. Check the channel's recent films and avoid the same kind twice in a row.
- Chapters may mix kinds. A place film can hold an animal chapter, a process chapter and an issue chapter. An animal film can
  step out to its habitat or a threat. Mix when it adds something; never add a kind only for variety.
- Each kind has its own natural order: a place by area or season, an animal by its day, year or life, an issue from sign to
  cause to consequence to response, a comparison point by point. Do not force all of them into one template.
- Issues: state what is measured, what is disputed and by whom. No blame, no slogans, no doom ending.

## Thread
The chapters share one thread: a place, a species, a problem or a guiding question. The intro says it as a question (the build
needs `question:` there). It may be open ("What makes this delta live?") or exact ("Why did the herds come back?"). Write the
thread in 2-3 sentences before any scene. If a chapter does not belong to it, drop the chapter.

## Research before structure
1. Collect facts: claim, source, limit (place, period, sample, what is still debated).
2. Check the library for each fact (`plan.py --species <sp> --region <r>`). A fact nothing on screen can support is cut or
   said in one line over a place shot.
3. Group the facts into chapters, choose each chapter's kind, estimate its length (below), then write.

Sources: your own knowledge, reliable published sources (peer-reviewed studies, field guides, research institutes;
WebSearch when a fact needs checking) and `input/books/*.md` for depth and true cases, not as the only source. Books: Grep
the species / place / behaviour, read only the hit ranges, paraphrase, never copy a sentence. Wild Ways and The Safari
Companion: African mammal behaviour; The Serengeti Rules: trophic cascades, keystone species; Cry of the Kalahari: Kalahari
field research; Rainforest Mammals: neotropical species; Tropical Nature: rainforest ecology; New Revelations of the
Americas: the human-shaped Amazon; Out of Africa: period colour only, no science. Each fact goes into the Screenplay's
research anchors. Never invent a number, date, name or study.

## Intro, 80-100 s
The subject (a land, an animal, a problem, an open mystery) -> 1-2 true, surprising facts -> the thread as a question -> the CTA as
the last line: storycraft.md "CTA" (one sentence, 15-25 words).

**Opening feeling: choose one per film** from its subject, and vary it between films (`form:` on 0.1 = the feeling + why):
- quiet: a land or an animal waking, an ordinary moment that will mean more later
- wonder: scale, beauty, something rarely seen
- hardship: the difficulty first; the opening shot is the force itself (an avalanche, burning desert heat, a wildfire, a flood, a
  storm) and the first line names what it means for whoever lives there
- puzzle: one strange true sign, unexplained
- change: the same place in two states
A strong opening states a real condition of this place. It is not a trailer: no hit, no riser, no outcome, no kill. After a hard
opening let the second or third shot breathe.

The picture opens at 0:00, the first line comes at 00:03.6: the first shot speaks alone, the first line continues it. For a
force of nature use two framings of the same event (opener wide, then the first line's shot).

Shots 1.5-6 s on the narrator's sentences (user 2026-12-20), real speed, f2 from any chapter, never two individuals cut as one;
`src:` on every picture shot = its chapter. 1 s of black, fade in; the intro ends on a landscape to black, a short black, chapter 1 from black.

**f2**: every intro shot exists in the library. No such landscape there = choose another opening feeling.
**fa2** (user 2026-12-20, as fa1): >= 90 % of the intro's picture shots are AI highlights of chapter 1 (`src:1`; doc-edit makes
them with Seedance, up to 66 s, and Muse where the 66 s run out): write the intro from chapter 1's strongest pictures, the force
of nature, a moment no clip shows. Chapter 1 may also get up to 42 generated shots (3-8 s) where the library has no picture
for what the narrator says (doc-edit). Generated shots are illustrations: the event must be true for this region and season, and the narrator
speaks of it in general ("every dry season, fires cross this plain"), never as footage of a named, dated event.

## Chapters
- Chapter 1 gives what the others need. It may open quietly; no attack or early climax is required. 1.1 `link:` = the part of
  the intro it takes up.
- Order by understanding, not by excitement: what the viewer must know first comes first.
- A chapter ends when its point is made, then hands over with a place, a species, a cause or a new question. No cliffhanger on
  an animal's fate.

Source keys (the build checks them):
- META `subject: <kind>`
- `topic: <kind> -- <what it tells>` on the chapter's first scene
- `fact: claim -- source -- limit`, one per scene, at least one per chapter; every number, name, date or study needs one
- `takeaway:` on the chapter's last scene: what we know now, what stays open
- `question:` in a chapter is optional: use it when a real question drives the chapter

## Chapter length: free
No fixed, equal, minimum or maximum length, no "chapter 1 longest", no fixed number of chapters. Only the film's total is
budgeted (`profile stories --type f`: `body_min`, `range`).
1. Per chapter list its points, the facts behind them, and the footage that can show them.
2. Estimate: voice time of the points + the pictures and natural sound they need to breathe. Write the minutes and the reason
   in the outline.
3. A dense mechanism, or a place with rich footage, gets more time. A clear, small point gets less. Very different lengths in
   one film are normal.
4. Two short chapters that make the same point = one chapter. A long chapter with two separate points = two chapters.
5. The sum misses the total: add or remove a real topic, or deepen one that has more facts and footage. Never stretch, repeat or
   cut a point short to hit a number.
The outline is a plan: adjust lengths again after the lines are written.

## Inside a chapter
Pick the movement that fits the kind and vary it between chapters:
- explain: observe -> ask -> evidence -> mechanism -> limit (behaviour, process, relationship)
- introduce: whole view -> parts -> who lives there -> what makes it special (place)
- portrait: first sight -> body and senses -> daily life -> others around it -> pressures (animal)
- examine: sign -> scale -> causes -> consequences -> responses -> what is uncertain (issue, event)
- investigate: the puzzle -> how it was studied -> result -> what it changed (discovery)
One new idea per voice block. After a hard idea leave a rest with natural sound and a picture that shows it.

## True cases
- At most one per chapter, about 60-90 s: how a behaviour was discovered, a recorded event, a field observation.
- It must prove or complicate a fact of the chapter. Say who, where and when only when the source does.
- Stock clips illustrate; they are not the recorded event. "Lions here hunt mostly at night", never "this lioness has not
  eaten for days".

## Voice
- Calm, precise, third person, present tense for behaviour. Explain a term in the same sentence that introduces it.
- Say how sure we are: "studies in the Serengeti show", "researchers think", "it is not yet known".
- Add what the picture cannot: cause, scale, time, comparison. Do not narrate visible movement.
- Not used: invented thoughts or motives, named heroes, "but she has no idea that…", "everything is about to change",
  "only one will survive", strings of rhetorical questions, superlatives without a source.

| Story voice (style 1) | Docs voice (style 2) |
|---|---|
| The calf is alone. Behind the grass, something is watching. Will it reach the herd in time? | A calf at the edge of the herd is easier to single out. Staying near the middle lowers that risk, and it is one reason herds bunch when a predator is near. |

## Pictures
- Every shot supports its sentence: the species, behaviour, place or scale being explained. The right or a similar species is
  fine for general behaviour; when the sentence is about one exact species, the picture must be that species.
- Ordinary behaviour is welcome: feeding, walking, grooming, resting when rest is the point. No quota of chases. No posing or
  staring shots without information, no slow motion in shot text.
- A hunt may appear as evidence: approach, distance, result, then what it explains. No gore, no hit / riser / whoosh.

## Ending
Close the way the subject asks: a place seen whole again, an animal understood differently, an issue with what is known and
what is open, a question answered. Join the chapters in a few lines and name what science has not settled. Do not list them.

## Example outlines (pattern only: kinds and lengths follow the material; check every fact before use)
Body about 31 min each.

**place** -- The Okavango Delta: a river that ends in a desert
1. process, 7 min: where the water comes from and why it arrives in the dry season
2. place, 10 min: channels, islands, floodplains; most footage, most species
3. relationship, 5 min: animals that shape the channels and islands
4. animal, 6 min: one species that depends on the flood
5. issue, 3 min: what could change the water, what is uncertain

**animal** -- The spotted hyena: not only a scavenger
1. animal, 5 min: body, jaws, senses
2. behaviour, 11 min: the clan, rank and calls; the hardest part to explain
3. comparison, 8 min: hyena and lion, who hunts and who takes
4. discovery, 4 min: how night observation changed its reputation
5. issue, 3 min: living near people

**issue** -- When the grazers disappeared: rinderpest and the Serengeti
1. event, 6 min: the disease and what it did to the herds
2. process, 12 min: grass, fire and trees without grazers
3. discovery, 5 min: how researchers connected the pieces
4. place, 8 min: the plains after the recovery

## Final review
Read only the `topic:` and `takeaway:` lines: is the thread clear, does any chapter repeat another? Could this outline be any
other film with the animal's name changed? Then it is a template: rebuild it from the material. Does each length follow from
its content? Is every number anchored? Does each shot support its line? Is any line there only to create suspense? Cut it.
