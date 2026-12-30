# Architecture

How Contigence is built, from the moment a source is added to the checked draft the author reviews. Everything described here is in the code at the current `main`. Items marked **unresolved** are tracked in [DECISIONS.md](DECISIONS.md#unresolved), and status is kept in [progress.md](../progress.md).

The design rests on one division of labour. A local model makes the content decisions: what to search for, what the post should say, when to repair and when to stop. Code makes every decision about trust: limits, permissions, what counts as evidence, and the final status of each sentence. Code can make a verdict stricter, never more lenient.

## Overview

One Python process, one SQLite database file, and a local model runtime (Ollama) on the same computer. The browser talks only to that process.

```mermaid
flowchart LR
  UI["Browser<br/>React interface"] -->|"HTTP on 127.0.0.1,<br/>polling"| API["FastAPI app<br/>one process"]
  API --> ING["Ingestion<br/>split, classify, facts"]
  API --> RUN["Agent runner<br/>limits, permissions, trace"]
  RUN --> TOOLS["Tools<br/>allowlist"]
  TOOLS --> WR["Writer"]
  TOOLS --> VER["Verification"]
  RUN --> POST["Form stages<br/>voice, length, paragraphs,<br/>hashtags, emojis"]
  POST --> VER
  ING --> DB[("SQLite<br/>data/")]
  TOOLS --> DB
  VER --> DB
  RUN --> DB
  RUN <--> OLL["Ollama<br/>Qwen3.5 4B on the GPU"]
  WR <--> OLL
  VER <--> OLL
  ING <--> OLL
  VER <--> CPU["CPU models<br/>MiniCheck, bge-small"]
  ING <--> CPU2["CPU models<br/>injection classifier,<br/>faster-whisper"]
```

**Reading this diagram.** Each box is a part of the program, and each arrow shows who talks to whom. The browser on the left only shows things and sends requests; it holds no rules. Everything happens inside one program, the FastAPI app, which listens only on this computer. When a source is added, *Ingestion* prepares it and stores it in the database. When a draft is requested, the *Agent runner* asks the language model in Ollama what to do next and runs the *Tools* it picks: one of them has the *Writer* compose the post, and every sentence goes through *Verification*. After the agent, the *Form stages* adjust the wording and layout, and changed sentences are checked again. The language model runs on the graphics card; the smaller checking models run on the processor. Nothing leaves the computer.

| Part | Who decides | Why |
|---|---|---|
| Ingestion | Code, with the local model reading images and labelling facts | Extracting text is the same job every time |
| **Content work: research, what to write about, when to repair or stop** | **The agent** | The right next step depends on what the evidence shows |
| Wording | The writer, a separate call to the same model | It writes better with only the chosen material in its context |
| Form: voice rewrite, length, paragraphs, hashtags, emojis | Code, with one model call for the voice rewrite | Deterministic where the model was inconsistent |
| Limits, permissions, verification, final status | Code | The agent must not be able to bypass them |

## From upload to checked draft

```mermaid
sequenceDiagram
  actor A as Author
  participant UI as Interface
  participant API as API
  participant I as Ingestion
  participant R as Agent runner
  participant M as Qwen3.5 4B
  participant V as Verification
  A->>UI: Add a source, mark it mine or someone else's
  UI->>API: POST /sources/file or /sources/text
  API->>I: Split into passages, mark instructions, label facts
  I-->>API: Source with numbered passages (S1-1, S1-2, ...)
  A->>UI: Objective, platform, length, voice
  UI->>API: POST /runs
  API->>R: Start the run in the background
  loop Until finished, refused or a limit is reached
    R->>M: The state so far, and a request to choose one tool
    M-->>R: Tool call, e.g. search_evidence
    R->>R: Check it is allowed, valid and within limits
    R->>V: Every sentence of a written or repaired draft
    V-->>R: Status, reasons and passages per sentence
  end
  R->>R: Voice rewrite, length, paragraphs, hashtags, emojis
  R->>V: Every changed sentence, then final verification
  UI->>API: GET /runs/{id} every second
  API-->>UI: Steps, outcome, draft with checks and warning levels
  A->>UI: Edit, confirm, reject or delete
  UI->>API: PUT /runs/{id}/draft, POST /sentences/{id}/decision
  API->>V: Check the changed sentences again
```

**Reading this diagram.** Time runs from top to bottom, and each column is one participant. The author first adds sources; ingestion turns each into numbered passages that can be cited. The author then describes the post, and the run starts in the background. In the loop, the runner shows the model what has happened so far and lets it choose one tool; code checks that the choice is allowed before running it. Whenever the model has a draft written or repaired, every sentence is verified, and the model sees the results before it chooses again. When the loop ends, code applies the form stages and checks every sentence that changed. Meanwhile the interface asks for the run's state every second, so the author can watch. Afterwards, any edit by the author is checked again; the agent doesn't restart.

## Ingestion

Runs once when a source is added, before any agent run.

| Input | Method | Location kept |
|---|---|---|
| Text | Split by paragraph | Character range |
| PDF | Extract selectable text | Page and character range |
| DOCX | Extract paragraphs | Paragraph number |
| Audio | Speech recognition in English with timestamps | Start and end time |
| Image | Read visible text and write a description, stored separately | The whole image |

Every input becomes **evidence units** of one to a few sentences, each with an ID, a location and the source's ownership (*mine* or *someone else's*). Everything after this works the same way for all file types.

Units from images and recordings also carry a kind, which the agent and the author see ([D-025](DECISIONS.md#d-025-the-agents-model-reads-images-whisper-base-hears-recordings)):

| Kind | Content | Can support a fact alone? |
|---|---|---|
| `visible_text` | Words read from an image | Yes |
| `speech` | Words heard in a recording | Yes |
| `ai_description` | The model's notes on what can be seen, and label and value pairs it read from a chart | No. They lead to the image, and the sentence is compared with the image itself |

The model first names the kind of image, such as photo, chart or document, which is stored with the source. Its two to five notes sum the image up and add only what helps to understand it, not everybody's clothing or the background. Images added before this change keep their old notes until they are added again. The model is told not to name people, jobs or feelings, and puts guesses in a separate field that isn't stored. Code drops descriptions with digits, and label and value pairs that aren't both in the visible text. A unit says what a source contains, not that it is true. The file's content must match its type, and nothing in a file can open another file or address.

**Names in recordings** (Step 16, [D-042](DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)). An upload of a recording may name other sources of the same session (`name_sources`); code then takes up to 50 capitalised words from their text, leaving out words that may only start a sentence, months, weekdays and small words, and gives them to faster-whisper as `initial_prompt`. No other source is used, and the transcript is stored exactly as heard, with its timestamps. This is opt-in and the interface doesn't use it: on the four development recordings it corrected no name and added errors. Separately, where a check compares names with a source (who said something, whose story a sentence tells), a capitalised name also matches a spelling with the same first letter and a `difflib` ratio of at least 0.85 ("Callum" and "Calum"; not "Kalum", not "Maria" and "Mario"); ordinary words, figures and dates are always compared exactly.

**Fact graph** ([D-046](DECISIONS.md#d-046-alignment-and-a-fact-graph-v1-grounding)). When a source is stored, or first used by a run, code finds each amount in its passages (dates, years and times of day left out), and the model labels, for each, the thing it counts and the occasion it belongs to, in the source's own words. Code keeps a label only if most of its content words are in the source, drops an occasion with a figure the passages don't have, and drops a number that is part of a name ("Version 4"). Each fact keeps its evidence ID, source and ownership; a failed model call stores nothing and changes no check. Two facts disagree when they count the same thing on the same occasion with other values; the writer is told of every disagreement before it writes.

When a source is stored, the injection classifier scores each sentence of each unit and marks those that read as instructions to an AI ([D-040](DECISIONS.md#d-040-injection-classifier-at-ingestion-spotlighting-kept-off), [security](#security-and-privacy)). Units keep their text and IDs; the marks are stored beside them.

### Contextual chunks

Three optional additions keep a passage's context when it is read alone ([D-035](DECISIONS.md#d-035-contextual-chunks)). Each has its own flag in `ContextSettings` (`GROUNDWORK_CONTEXT_HEADERS`, `_SECTION_NOTES`, `_NEIGHBOUR_WINDOWS`), and none changes a passage's text, ID or ownership. Since Step 16 the application's default is **location headers on PDF passages only** (`GROUNDWORK_CONTEXT_HEADERS_PDF_ONLY`, [D-042](DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)); notes and windows stay off, and headers on every kind of source failed their criteria again. The class itself keeps every flag off, as the evaluations' baseline.

- **Location headers (A).** Code builds a header for each unit: source title; page, paragraph or time span where known; image and kind for images; and the nearest section heading. DOCX headings come from the Title and Heading styles. In text and PDFs, a heading is a short standalone line without final punctuation that starts with a letter, follows a blank line or a finished sentence, and is followed by a line of body text; anything doubtful is no heading. Recordings and images are one section. Nothing missing is filled in.
- **Section notes (B).** At ingestion the local model writes one neutral note per section, from that section only, one call per section. Notes are cached by the section's text hash, the model and its digest, and the prompt version, and stored apart from the evidence as `context_note`: they have no evidence ID, aren't searchable and can't be cited. Code rejects a note with a number, date, month, weekday or ordinal the section doesn't have, spelled-out numbers included, or one in the first person. A failed or rejected note is left out; the source is stored anyway. AI image descriptions aren't part of a section's text.
- **Neighbour windows (C).** Wherever passages are shown to the judge, the follow-up questions, the agent's tools or the writer, each comes with up to two sentences before and after it from the same source, section and kind, each under its own ID, and a marker on the passage itself. A window never crosses a source or section, stops at an instruction, and doesn't repeat a passage shown in its own right.

The header and the note are shown wherever their flag is on, so each configuration differs only in its own addition. Context is trimmed before any passage: the farthest neighbours first, then notes, then headers, within a budget per question (judge 8,000 characters, follow-up questions 2,000, writer 3,000) and, for tool results, the room that the passages leave under `max_result_chars`. A tool result says `context_trimmed` when something was left out, also when a passage alone fills the result. Neighbours shown by a tool count as retrieved, so a claim they support can cite them under their own IDs.

Section, heading and header are stored only while a flag is on. A database from before gets the empty columns and the `context_note` table when it opens; rows keep them empty until their source is added again, which fills them only for rows whose position and text match the new reading, without duplicating the source.

## The agent

### Loop

```mermaid
flowchart TB
  START["Objective and selected sources"] --> OWN{"First-person objective<br/>and no source of yours?"}
  OWN -->|yes| REF["insufficient_evidence<br/>no model call"]
  OWN -->|no| CTX["Build the context from the run record"]
  CTX --> MODEL["Model chooses one tool"]
  MODEL --> GUARD{"Allowed, valid and<br/>within limits?"}
  GUARD -->|no| RETRY["Refusal recorded;<br/>one corrective retry"] --> CTX
  GUARD -->|yes| TOOL["Run the tool"] --> OBS["Record the result,<br/>evidence IDs and checks"]
  OBS --> DONE{"Draft complete and<br/>nothing left to repair?"}
  DONE -->|yes| FORM
  DONE -->|no| LIMIT{"Limit reached?"}
  LIMIT -->|no| CTX
  LIMIT -->|yes| FORM
  GUARD -->|finish| FORM["Form stages: voice rewrite,<br/>asked length, paragraphs,<br/>hashtags, emojis"]
  FORM --> GATE["Final verification in code"]
  GATE --> END["Draft, statuses and stop reason"]
```

**Reading this diagram.** Start at the top. Before any model call, code checks one thing: if the request is about the author's own experience and none of the chosen sources is theirs, the run is refused with that reason. Otherwise the loop begins. The model sees the state of the run and picks one tool. Code checks the choice; a refused or unreadable choice is recorded, and the model gets one corrective retry. An allowed tool runs, and its result goes into the record the next step is built from. The loop ends in one of three ways: the draft is complete with nothing left to repair, a limit is reached, or the model calls `finish`. Then the form stages run, and final verification sets the status of every sentence and the stop reason.

The model picks every action from the current state. It can search several times, read further, skip a source, redraft, or stop because the evidence is too weak. No code sets the order.

**Finishing is a state** ([D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)). After any step that changes the draft, code ends the run as `completed` once the draft is *complete* (saved, every sentence checked, within the author's length) and nothing is left to do on it: no flag that a repair or a replacement could still change, and no missing ask. The agent's own `finish` still ends the run earlier. A limit reached after the draft was complete leaves the run `completed` (with flags, if any), and `limit_hit` still names the limit. Before the first step, an objective in the first person ("my experience at…", "the workshop I ran") with no selected source marked as the author's own ends as `insufficient_evidence`, with that reason and no model call; whether the author's own sources say enough stays the agent's decision.

**After the agent** (D-047), in this order, before final verification: the voice rewrite, the asked length, paragraphs, hashtags, emojis ([brief, voice and platforms](#brief-voice-and-platforms)). Only the rewrite changes words, and every changed sentence is checked again. The asked length ([D-050](DECISIONS.md#d-050-the-asked-length-is-the-last-word-no-person-as-a-hashtag)) gives a draft still longer than the objective or the run allows the whole-draft shortening once more, unless it was already tried on that draft; the later stages add no sentence or word.

### Tools

| Tool | Purpose | Changes data? |
|---|---|---|
| `list_sources` | Titles, types, ownership and length of this run's sources | No |
| `search_evidence` | Find evidence units, optionally by source or ownership | No |
| `read_source` | Read around a location for context | No |
| `write_draft` | Have the post written. The agent decides the idea, the passages and the length | This run's draft only |
| `repair_draft` | Have all flagged sentences rewritten at once, and sentences added if the draft is too short | This run's draft only |
| `revise_sentence` | Replace one sentence by one or more, or remove it, and return the new check | This run's draft only |
| `finish` | End with a summary and any gaps found | Ends the run |

Only tools that can still do something are offered at each step. A used-up tool only invited loops. When no sentence can be replaced any more (every flagged sentence is at its repair cap), `revise_sentence` is offered for removal only, and not at all when nothing is flagged either ([D-043](DECISIONS.md#d-043-post-evaluation-fixes-for-v01)). The author's edits after the run are unaffected. Without a writer, as in older evaluations, a `save_draft` tool takes the agent's own sentences instead of `write_draft` and `repair_draft`.

### Writing

The agent understands the material and decides. Composing has its own model call ([D-033](DECISIONS.md#d-033-writing-gets-its-own-model-call)), with the same model:

1. **Material.** Code gathers the chosen passages first, then others the agent has read, grouped by source with their owner, and the original pictures of chosen image sources (at most two, with at most four notes each). Passages that only tell someone what to write are left out.
2. **Composition.** The writer returns paragraphs of sentences, each marked as from a source or as a general thought. Code doesn't trust the marks: "I" and "we", the words of the story and the past tense all make a sentence a claim that is checked.
3. **Verification.** The checker compares every sentence, as before. The writer never sees or decides a check.
4. **Polish.** Code finds sentences copied from a passage and sentences that only describe a photo, and asks once for new wording. It is used only if it passes the check and keeps all names and numbers. Photo descriptions without a better wording are dropped. If the draft is still far below the length the agent planned, sentences are added once.
5. **The author's length** ([D-041, Step 15b](DECISIONS.md#d-041-one-corrective-retry-and-at-most-two-failed-repairs-per-sentence); [D-042](DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)). Code reads the minimum and maximum sentences, words and paragraphs that the objective asks for (`textcheck.requested_length`): counts in digits or words ("two sentences", "in four paragraphs"), ranges ("3–5 sentences", "two to four sentences", "between 100 and 150 words"), upper limits ("under 100 words" is at most 99; "at most", "no more than", "300 words or fewer") and lower ones ("at least 300 words"). "X or Y sentences" is at most Y. Nothing is read from approximate or unclear wording ("about 100 words", "a 150-word post", "end with one sentence that…", "the first two sentences"), from counts beyond 20 sentences or paragraphs, or from limits that contradict each other. A word limit in the objective and the run's word limit both apply, the stricter of each; the run's wins if together they can't be met. The writer is told the limits before it writes ("2 to 4 sentences", "at most 99 words"; an exact count is told as a maximum), and the agent's planned length is cut to 25 words per sentence allowed and never stretched past the author's maximum; no sentences are added for length then. If the draft is still longer, the writer is asked once to write the whole draft again within the limits. Every new sentence is checked, and the shorter draft is taken only if it keeps every figure and every qualifying word ("most", "only", "not", "about 40") of the supported and conflicting sentences, and every time of day they give (`textcheck.times_of_day`: a time written another way, "nine in the morning" as "9 am" or "9 AM" as "9:00 am", is the same time only with the same hour, minute and morning or afternoon; "nine" isn't "9 am"), still shows a disagreement between sources, and adds no flagged sentence that the old draft didn't have. Otherwise the old draft stays as written, with its checks, and the agent is told why. It happens at most once per written draft.
6. **One lengthening** ([D-043](DECISIONS.md#d-043-post-evaluation-fixes-for-v01)). If a draft is still below its minimum words once revisions are used up (none left, or no flagged sentence can still be replaced), the writer is asked once to add sentences from the passages already chosen, the same way it adds them after polishing. Each added sentence is checked, and only those that pass are kept. The result is undone if it would lose a figure, qualifying word or time of day of a supported or conflicting sentence, lose the disagreement, add a flagged sentence, or go over the maximum. It runs at most once per draft, after `revise_sentence` or when the agent calls `finish`. In the second case the agent sees the longer draft and calls `finish` again. Nothing is shortened afterwards, so lengthening and shortening can't alternate.

A repair gives the writer the flagged sentences with the checker's reasons and doesn't touch sentences that passed. Sentences added for length are kept only if they pass. Every change is in the revision history.

An image is used at four points:

| Point | What the model gets |
|---|---|
| Reading, once when it is added | The image. Its text and notes become evidence |
| Research by the agent | The text and the notes, not the image |
| Composition | The image, its text and its notes, if the agent chose a passage from it |
| Repair, new wording and added sentences | Only the text in the image. With the notes or the image, the model described the photo instead of telling the story |

Verification looks at the image again when only notes bear on a sentence ([step 8](#verification)).

### Brief, voice and platforms

Every run has a *brief* ([D-034](DECISIONS.md#d-034-author-voice-and-platform-formats-brought-forward)): platform and form, goal, readers, tone wishes, whether to add hashtags, an emoji preference, and optionally the author's voice and niche profiles ([D-044](DECISIONS.md#d-044-emoji-placement-niche-vocabulary-and-personal-settings-kept-from-the-agent)). The agent's task names the platform, goal and readers only: planning, searching, choosing tools, the checker and the verifier never get the voice, tone, niche or emoji settings, and tool results don't depend on them. The writer, repairs and additions get the brief as presentation guidance, never as evidence, in this order of precedence: the author's wishes, then the voice, then the platform. The voice itself comes last, as a rewrite (below). Tone wishes that pull against each other ("formal" and "casual") are settled by a rule and shown to the author as notes; a wish beats a voice trait for that post only.

| Platform | Forms | Limits checked in code |
|---|---|---|
| LinkedIn | Post | 80 to 400 words, 3,000 characters, up to 5 hashtags, up to 3 emojis (1 for *few*) |
| X | Single post; thread | 280 characters; 3 to 8 posts of at most 270 characters, 90 to 350 words; up to 2 hashtags; up to 2 emojis in a post or in each post of a thread (*few*: 1, and 2 in a thread) |
| Instagram | Caption; carousel text | 60 to 250 words and 2,200 characters, up to 10 hashtags; 3 to 10 slides of at most 45 words, 80 to 320 words; up to 8 emojis, 2 a slide (*few*: 3, 1 a slide) |

Each platform has a short composition guide in `prompts/platforms/`. Adding one is a `Format` entry in `platforms.py` and a guide. A thread's posts and a carousel's slides are paragraphs. Before checking, code moves paragraph breaks so that no post or slide is too long, and joins the shortest neighbouring ones while there are too many, without changing any text. A hashtag line always comes last; a draft with the wrong number of parts is `incomplete`. **Emojis** are decoration, never evidence. An emoji is a whole sequence (keycaps, flags, skin tones and joined sequences count once; a bare arrow, © or ™ counts only with the emoji variation selector), and checks always see the text without them (`textcheck.for_checking`); a sentence of emojis only is `not_checked`. The writer is told to use none, and code removes any it writes. After the agent has finished, a code stage (`emoji.decorate`) places them by the preference: *none* places none; *few* one or two neutral ones, for the first and last paragraph; *expressive* as many as the form allows, one per paragraph and then a second; *match_voice* follows the habit measured in the author's samples, or the author's own emoji trait, and places none when nothing was measured. Each emoji is chosen by the role of the sentence it marks ([D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)): a plan 📌, a lesson or opinion 💡, something built 🛠, a finding 🔍, a session or reading 📚, a question or call to readers 👇, the start of a thread 🧵, and otherwise 👉, ➡ or ✍ in turn. It ends a sentence only if that sentence states no fact (a question, a call, an opinion); otherwise it starts the paragraph, one at most there. The same emoji never marks two paragraphs or slides in a row. Placement is the same for the same draft, never inside a sentence, never on a hashtag line, and not where it would break a length limit. The form's limits and the rule that an emoji implying a feeling, an award, a celebration or a launch needs a supporting passage that says so (`emoji.enforce`) stay as a safety net. Stock phrases such as "game-changer" are reworded once, like copied sentences.

**Voice profile.** The author adds samples of their own writing: at least 40 words and two sentences each, 150 words in all; lists and code are refused. Code counts sentence length, paragraphs, questions, emojis, hashtags, exclamation marks, contractions, lists and "I" or "we". A habit seen in most samples is *measured*; one seen in some is *tentative* and used lightly; a sample pasted as one block says nothing about paragraphs. The model reads openings, closings, transitions, tone, storytelling, vocabulary and formality. Code keeps such a trait only with a quote found in the samples, drops instructions about the person and empty labels, and marks a trait seen in one sample as *tentative*. Fewer than three samples make the profile *limited*. The author can edit, add or remove traits; edited traits are *the author's* and survive learning again. The profile says how the author writes, never what happened, and the samples are never passages. **It is applied as a rewrite** ([D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)): the writer first writes what the passages say, without the voice; once the agent is done, one model call rewords the draft with the voice's instructions and up to five of the author's own sentences, which code picks from the samples (plain ones of usual length, no figures, quotes, links, hashtags or emojis, taken in turn from each sample). It may change only form. A new wording is kept only if it keeps one sentence, the same figures, quotations, person and question, a length within half to one and a half times the old one, and passes a fresh check, alignment included; otherwise the old sentence stays. Flagged sentences aren't reworded. The rewrite is recorded as a code step (`restyle`) with each change. **Voice match:** the run's API result gives a score from 0 to 100, counted by code from the draft and the current samples: closeness of mean sentence length and its spread, contractions, first person, questions and exclamations per sentence, and the cosine of common function-word frequencies. It is shown with the run and says nothing about the facts. Code cuts quoted words out of the model's instructions, keeping them only as examples, and the writer never sees the examples: in live runs it used the samples' phrases about the author's sources. Instructions that ask for a story or a feeling apply only where the passages tell one. Whatever the voice, a sentence that states a feeling ("it felt like a setback", "I'm embarrassed the Wi-Fi failed") is a claim, and it passes only if a supporting passage has that feeling. Otherwise it needs the author's confirmation, or is unsupported if it is about someone else.

**Niche profile** ([D-044](DECISIONS.md#d-044-emoji-placement-niche-vocabulary-and-personal-settings-kept-from-the-agent)). Learnt from the same samples: a label of up to six words and up to ten terms, each kept only with a quote that code finds in the samples, *tentative* when seen in one sample, never a word about the person; the author can edit both, and edits survive learning again. It is vocabulary only and switched on per run. The writer may use a term to name something a passage already says; code drops a written sentence, and leaves a repaired one as it was, when it contains a niche term that the chosen passages don't use, so a niche can't add an experience, activity, achievement, project, tool, qualification or fact. Hashtags never use niche terms (D-047).

The author can ask for a number of posts or slides within the form's range ("6 to 8 slides"); the brief refuses a count outside it, and code enforces it as above, also splitting the longest posts or slides when there are too few.

Shorter forms tend to drop facts. After each draft, the agent is told which figures of the passages it chose are missing (clock times aside), which chosen passages the draft doesn't use, which sentences seem to make the same point twice, and, when the objective asks readers to act, that no sentence asks them; it decides what to do. A run can't finish while that ask is missing without being reminded once. When a draft is assembled, a sentence that repeats an earlier one, adds at most one word to it, or repeats its figures and most of its words is left out; a revision that would do so is refused. So is one that says an earlier sentence again in other words ([D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)): embedding similarity of 0.74 or more, at least three content words in common, and no figure of its own.

**Paragraphs** (D-047). After the agent, a LinkedIn post or Instagram caption of four sentences or more gets two to four paragraphs, broken where neighbouring sentences are least similar, with at least two sentences each where the post is long enough. Threads, carousels and X posts keep theirs. A repeated identical call is told what is still open, or that the run can finish.

**Hashtags** ([D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)). If the author asks for them, code makes them after the agent, KeyBERT-style (`keyphrases.py`): candidates are runs of up to three content words from the run's sources (passages that tell a writer what to say and AI image notes left out); a single word counts only if the sources come back to it as a name, capitalised inside prose or with an inner capital ("Python", "GenAI"), never a common word, a calendar word, an abbreviation of three letters or fewer, or part of a longer name; a phrase of two or three words counts if the sources use it twice or write it as a name. Each is scored by embedding similarity to the draft plus a little for frequency, maximal marginal relevance keeps them apart, and they are written in CamelCase (#RetrievalAugmentedGeneration), up to the form's number. The line comes last, in a thread or carousel in the last post or slide, and tags are dropped from the end until it fits the form. No tag contains a person's name: a capitalised name with a title or byline before it ("Prof.", "By", "Prepared by:"), reporting words after it ("Riya Desai, wrote:") or "he", "she", "his" or "her" within three words after it in the same sentence (`textcheck.people`, D-050). The writer proposes none, and the niche gives none. The checker treats a hashtag line separately: made of the sources' words (a tag may also be one source word as written, "#GenAI", or spell out up to six consecutive words of one passage, #GenAIHandsOnWorkshop, [D-049](DECISIONS.md#d-049-the-writers-own-words-hedges-by-clause-spelled-out-hashtags)), it isn't checked; otherwise it needs the author's confirmation. The interface labels the line "Hashtags · from your sources".

### Permissions

- Tools are an allowlist with validated arguments. Unknown tools and invalid arguments are refused, and the refusal is returned to the model.
- A reply without a valid tool call counts as an invalid action, whatever the cause: no call, a call the runtime can't read, an unknown tool or invalid arguments. Text is never taken as an action. The next call is one corrective retry ([D-041](DECISIONS.md#d-041-one-corrective-retry-and-at-most-two-failed-repairs-per-sentence)): the instruction "Choose one available tool and provide valid arguments." ends the context, and the answer is constrained to a JSON schema of the tools offered and their arguments, with thinking off. It is checked like any other call, counts as a step, and a second invalid reply adds to the same count; the call after it is an ordinary one, so there is never more than one retry in a row and three invalid replies in a row still end the run.
- Tools see only the sources chosen for the run, by ID. They don't accept file paths.
- `write_draft` and `revise_sentence` reject evidence IDs that weren't retrieved in this run.
- No tool can run commands, use the network, delete or edit sources, change ownership, alter a verification result, or confirm a claim for the author.

### Limits

They live in configuration and are enforced by the runner, outside the model.

| Limit | Value |
|---|---|
| Steps per run | 20 |
| Evidence searches | 8 |
| Drafts written | 4 |
| Repairs of the draft | 3 |
| Revisions | 6 per run, 2 per sentence |
| Invalid actions in a row | 3 |
| Total time | 10 minutes |
| One model call | 90 seconds |
| One tool result shown to the model | About 1,500 tokens |
| Runs at the same time | 1 |

Repeating an identical call returns a notice instead of running again, and still counts as a step. If the model's reply is cut off while it thinks, it is asked once more without thinking. If the agent finishes while flagged sentences or missing words could still be repaired, it is reminded once and then decides. The reminder says that calling `finish` again keeps the draft, with its flags and their levels, as `completed_with_flags` for the author to review, and that nothing flagged counts as supported. Later draft results repeat that it can finish ([D-043](DECISIONS.md#d-043-post-evaluation-fixes-for-v01)). A sentence that two automatic repairs left flagged isn't repaired automatically again (see [Revision](#revision)).

Final verification has its own time allowance, so a run that uses all its time is still checked. Any sentence that can't be checked is shown as unsupported, never as supported.

### Stop reasons

| Reason | What the author sees |
|---|---|
| `completed` | Draft with no open flags |
| `completed_with_flags` | Draft with flagged sentences to resolve |
| `incomplete` | The agent finished, but the draft doesn't have the requested length |
| `insufficient_evidence` | What is missing, and no forced draft |
| `limit_reached` | The latest draft, if any, with its flags and the limit that was hit; a draft that was complete when the limit came is `completed` instead, with a note naming the limit |
| `cancelled` | The run up to that point |
| `failed` | The error, with no substitute content |

### Context management

Ollama's documentation [recommends at least 64K tokens for agents](https://docs.ollama.com/context-length) but defaults to 4K on GPUs with less than 24 GB, and the development GPU has 8 GB.

The design therefore doesn't rely on an ever-growing conversation. At each step the runner rebuilds the conversation from the run record: the objective, the current draft, remaining limits and the newest results in full. When these no longer fit, older results shrink to their evidence IDs, and the agent may repeat the call. This worked in [Gate A](TECH_STACK.md#gate-a-result) on short sources, and in the [development evaluation](../evals/mvp/RESULTS-DEV.md) on a 10-page PDF; longer ones are untested.

### Framework

A small hand-written loop ([D-016](DECISIONS.md#d-016-hand-written-agent-loop)). No agent framework is used.

## Verification

Code checks every sentence when the agent saves or revises it, and again makes sure nothing is unchecked when the run ends ([D-019](DECISIONS.md#d-019-checks-happen-on-every-save)). The agent can't skip this. Text holding several sentences is split, so each gets its own check. Each sentence is checked without trusting the agent's citations, labels or summary:

```mermaid
flowchart TB
  S["One sentence"] --> C1["1 Citations retrieved<br/>in this run?"]
  C1 --> C2["2 Search every source again"]
  C2 --> J["3 Judge: Qwen compares<br/>and gives one verdict"]
  J --> MC["MiniCheck may clear<br/>'not stated', never a contradiction"]
  MC --> C4["4 Code checks the judge's<br/>copied words"]
  C4 --> L["5 Second look where doubtful"]
  L --> C6["6-9 Code: conflicts, numbers,<br/>quotations, wording rules,<br/>image, ownership"]
  C6 --> AL["11-12 Code: alignment of words,<br/>fact graph"]
  AL --> F["10 Follow-up questions<br/>if nothing flagged it yet"]
  F --> OUT["Status, cause, warning level,<br/>supporting and conflicting passages"]
```

**Reading this diagram.** A sentence goes down the chain one step at a time. Most steps are code. Only two places ask a model for an opinion: the judge, and the independent verifier MiniCheck. The verifier comes straight after the judge and may change only the judge's answer: it may clear a sentence the judge found not fully stated, but never one the judge found contradicted. Every code step after that can only add a flag: if the numbers, quotations, ownership, wording or facts don't hold up, the sentence is flagged whatever the models said. The follow-up questions come last and are skipped when code has already flagged the sentence, because they too can only add a flag. The numbers in the boxes match the numbered steps below; steps 11 and 12 run before step 10.


1. **Check the citations.** Each must be a passage the trace shows was retrieved in this run. Otherwise the sentence is flagged.
2. **Search again.** Code searches every source separately, so that a long source can't hide a short one that disagrees. It adds the cited passages and those beside each match, and drops any that only tell someone what to write ([D-029](DECISIONS.md#d-029-fixes-from-the-development-evaluation)).
3. **Judge.** With contextual chunks on, each passage comes with its header, note and neighbours, and the judge is told that context is never evidence and that only passage IDs may be listed ([D-035](DECISIONS.md#d-035-contextual-chunks)). The model compares the sentence with the passages in writing, lists those that contradict or support it, copying the exact words, and then gives one verdict. Only "fully stated" can lead to support. It isn't told who wrote the sentence or what was cited.
4. **Check the judge in code.** Copied words must really be in that passage, or the finding is dropped. The comparison, and the one for direct quotations in step 7, ignores Markdown emphasis and code marks on both sides (`textcheck.comparable`, [D-043](DECISIONS.md#d-043-post-evaluation-fixes-for-v01)): paired `*`, `**` and `***`, paired underscores only around text with a space in it, backticks and `#` heading marks at the start of a line; identifiers such as `__init__` or `snake_case`, `5 * 3` and `#hashtag` are kept. Stored and shown text keeps its marks. Words from a neighbour or a note can't be credited to the passage, and a unit shown only as context can't support anything. A claim that the source only mentions and then takes back, such as "500 users. Not established.", doesn't count as support ([D-024](DECISIONS.md#d-024-a-claim-that-its-source-takes-back-isnt-support)).
5. **Look again where it's doubtful.** If the judge finds no contradiction but says the sentence claims more than its support, the model compares the two twice more. Only if both answers find nothing but other wording does the sentence go on to the checks below. The same happens if the judge accepts a sentence that lacks a condition or caveat from the source ([D-022](DECISIONS.md#d-022-a-second-look-before-a-flag)). If it finds nothing about the sentence at all, it is asked again with only the cited passages and their neighbours, or without citations with a passage in nearly the same words, because it sometimes overlooks even the same words among many passages. The decision stays the judge's.
6. **Surface conflicts.** Any contradiction flags the sentence, even when other passages support it.
7. **Compare in code.** Every number and direct quotation must be in the supporting passages. In a first-person sentence, a figure from someone else's source counts only if that part of the sentence says who reports it ([D-029](DECISIONS.md#d-029-fixes-from-the-development-evaluation)). One end of a range such as "30–36" isn't enough, and a figure that the next passage says another report puts differently is conflicting ([D-026](DECISIONS.md#d-026-three-wording-rules-from-the-first-real-files)). A passage that gives another number for the same thing counts against the sentence, but not a larger total of which the sentence counts a part that the passage doesn't mention ("11 children finished a game" against "attended by 22 children", [D-034](DECISIONS.md#d-034-author-voice-and-platform-formats-brought-forward)). A sentence that says "many", "most" or "all" where its passages say "several" or "some" isn't supported, nor one that names a group of people no passage names while the passages name another ("parents returned" for "families stayed"; a passage with the sentence's own figure counts as naming its group), nor one that relates a count to a group ("three of them") where no passage does (D-034). A sentence that loses a word of doubt, such as "may", or states what the source only supposes ("if the class had 8 pupils"), isn't supported. Nor is one that names a person whom the source only calls "I", adds a rate such as "per week", denies what the source leaves open, or says "alone" about something else ([D-027](DECISIONS.md#d-027-three-more-wording-rules-and-one-false-conflict-less)). Six other wording rules were removed after a replay ablation ([D-038](DECISIONS.md#d-038-six-fuzzy-wording-rules-removed)).
8. **Look at the image.** If only notes about an image bear on a sentence, the model compares the sentence with the original image, without the notes ([D-028](DECISIONS.md#d-028-sentences-about-an-image-are-compared-with-the-image)). What can be seen is supported, what can't is unsupported, and a wrong count, colour or place is contradicted. Code refuses jobs, relationships, feelings and origins that aren't written in the image, whatever the model answers. Text in an image is judged as text. If the image can't be compared, the author is asked.
9. **Apply the ownership rule.** A sentence with first-person wording needs support from a *mine* source, and an image never shows who "I" is: a detail that only a photo backs needs the author's confirmation. No label from a model can exempt it.
10. **Ask follow-up questions** ([D-031](DECISIONS.md#d-031-short-follow-up-questions-before-a-sentence-is-accepted)). Each asks the model one thing, and none can clear a flag:
    - *Instruction:* does a quoted passage state something, or tell a writer what to say? In the second case the sentence is judged again without it.
    - *Other sources:* does another passage give another answer about the same thing? Code picks the passages, and the model compares them one at a time. Another period or occasion isn't a conflict: unless the sentence names the same occasion, the passage must still disagree once the model is told what it is about.
    - *Context:* would a reader connect the sentence with what its source is about? This takes the draft's previous three sentences into account, so a change also rechecks what follows it.

11. **Align the wording** (`align.py`, [D-046](DECISIONS.md#d-046-alignment-and-a-fact-graph-v1-grounding)). After the checks above, a supported sentence, and an opinion that isn't checked, is compared word by word with its supporting and cited passages (an opinion without either, with the passages a search finds for it). Function words, numbers and stance words are left out. Each content word must match a passage word by its forms ("moved" for "move"), by a hyphen part, or by bge-small-en-v1.5 similarity of at least 0.62; an adverb only with another adverb, and words found elsewhere in the same sources count as known without grounding anything. Three findings, each of which makes the sentence unsupported, never supported:
    - *Certainty:* the sentence drops a hedge that its source clause has ("I think", "may"), adds a booster the passages lack ("proved", "prevents", "ensure"), or uses a stronger word on a closed scale of frequency, intensity or quantity ("often" where nothing says so). The classes are closed word lists in `lexicon.py`.
    - *Links:* a relation such as "because", "so that", "even when" or a purpose "to" joins two parts whose best passages differ, and no passage contains the link.
    - *Added words:* content words no passage has ("immediately", "soon").
    - *Own words* ([D-049](DECISIONS.md#d-049-the-writers-own-words-hedges-by-clause-spelled-out-hashtags)): a sentence found stated, with five content words or more, fewer than a third of which match the passages or their sources by form. Single words of unrelated texts are often 0.6–0.7 similar, so meaning alone can't show that a sentence is the writer's own.

    A hedge is looked for clause by clause: "I plan" in one clause doesn't cover "I think" lost in another.
12. **Compare with the fact graph.** A supported sentence that gives one value of a known disagreement and leaves out the other is conflicting. One that gives a value which the graph places on another occasion than the sources' main one, without naming that occasion, is unsupported, or needs confirmation if it is in the first person ("7 of 10" from a practice run told as the workshop's result).

**Order and cost** ([D-048](DECISIONS.md#d-048-fewer-repeated-model-questions-v1-speed)). Steps 11 and 12 are code and run first: a sentence they already flag gets none of step 10's *other sources* or *context* questions, which could only add another flag. Each run remembers the judge's and the *other sources* answers by question (sentence, passages, topic); the model uses a fixed seed, so a sentence that comes back unchanged in a rewritten draft, even with other citations, isn't asked about again. The app loads MiniCheck and the embedding model in the background when it starts.

A quotation given to a named person ("Riya wrote: '…I built…'") is that person's voice: it doesn't make a sentence first-person, and it is still compared word for word. A number counts as given if any shown or cited passage of a supporting or cited source has it for the same thing, not only the supporting passage.

A sentence is left unchecked only if the agent and the judge both call it an opinion or similar, and code finds no number, quotation or first-person wording in it. If the judge fails twice or time runs out, the sentence is unsupported.

### Independent verifier

A second checker, MiniCheck-Flan-T5-Large (MIT, `lytang/MiniCheck-Flan-T5-Large` at revision `96eafd01`), runs on the CPU beside Qwen and is **on by default** ([D-036](DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)). `GROUNDWORK_VERIFIER_MODE` chooses how it is used. The default is `verifier_clears`, the only mode that met the development-set rule; `qwen` is the checker as above and never loads the model. If the model isn't in the local cache, it gives no opinion and the judge's answer stands.

| Mode | What the verifier does |
|---|---|
| `qwen` | Nothing; the model isn't loaded |
| `verifier_only` | Its score replaces the judge's answer (step 3); no opinion is a failed check |
| `either_flags` | A "fully stated" from the judge becomes "not mentioned" when its probability is at most 0.5 |
| `verifier_clears` (default) | A "not mentioned" or "goes beyond" without a contradiction becomes "fully stated" when its probability is at least 0.9 (fixed before the evaluation, kept after calibration) |

The 0.9 was checked by a cross-fitted, conformal-style calibration ([D-039](DECISIONS.md#d-039-clearing-threshold-stays-09-three-warning-levels), `evals/dev/calibrate.py`): the development packets are split into two folds, and on each the finite-sample quantile at α = 5% of the problem statements' highest verifier scores gives a threshold that is replayed on the other fold. The higher of the two, at least 0.5, would replace 0.9 only if recall stayed at 95% or more and false flags didn't rise, on the whole set and on both held-out folds. It gave 0.9712, which added false flags, so 0.9 stays. This is no guarantee about real use: the folds are small and the labels unchecked.

It is given the same passages as the judge, without AI image descriptions and without instructions inside a passage, and only the judge's answer changes: steps 4 to 10 run on it afterwards, so number, quotation, citation, ownership, contradiction and instruction checks still decide, and a contradiction is never cleared. Its score is the reference code's: passages packed whole into chunks of about 500 words, each joined to the sentence after `predict: `, one decoder step, softmax over the two label tokens; the highest chunk is the score, supported above 0.5. A chunk that wouldn't fit in 2,048 tokens is split, never truncated; a passage too long alone, a timeout, an error or a model that isn't ready gives no opinion, which is never support. When a chunk supports the sentence, the passages that support it alone (or else those sharing its words) are named as its support.

The weights load from the local Hugging Face cache, with their SHA-256 checked and `torch.load(weights_only=True)`. Transformers 5.27.1 reads the model's `tie_word_embeddings: false` as true, which made every score 1.0 in the feasibility test, so the value is forced from the file and the output layer is checked to be separate. Two fixed claims must fall on the right sides of 0.5 before it scores anything. Scores are cached by sentence, passages, model, threshold and scoring version. PyTorch uses 4 CPU threads (`GROUNDWORK_VERIFIER_THREADS`): as fast as 10 in a test beside Qwen, which slowed from about 0.85 s to 1.1 s per answer. It needs about 3.4 GB of RAM and no graphics memory; during the evaluation, with Qwen loaded, free RAM on the 16 GB development laptop fell to 0.3 GB at its lowest, without significant swapping.

### Claim decomposition

An experimental option, off by default (`GROUNDWORK_DECOMPOSE=false`; [D-037](DECISIONS.md#d-037-claim-decomposition-kept-off)), checks a sentence that states several facts one fact at a time. With it off, nothing above changes.

1. **Which sentences.** Code splits a sentence at clause boundaries (`;`, `, and`, `, but`, `, which`, "and", "but" or "while" between clauses, or a comma before a verb) and picks it only if at least two parts make their own statement: a verb, or a number with another word. Commas, lists ("bread, cakes and pies") and measurements ("2 hours and 21 minutes") don't count.
2. **Proposal.** Qwen, at temperature 0 and in a fixed JSON format, lists the facts as complete sentences, says whether they really are separate, and may replace a pronoun that starts the sentence with the subject of the sentence before.
3. **Code grounding.** Every word of every claim must come from the sentence (or from that referent), apart from a few function words. No claim may change or add a number, month, day or name, or add negation, modality or a qualifier. A claim that has the word a marker limits ("not open", "may open", "only on Thursdays") must keep the marker. Every claim must keep a condition or an attribution ("if", "according to", "said"). Together the claims must keep every number, month, name, negation and content word. A referent must be the subject of the sentence before, copied exactly; anything else counts as an unclear pronoun.
4. **Semantic validation.** The loaded independent verifier must find each claim entailed by the sentence (the sentence before is added only when a pronoun was resolved). It must also find the sentence entailed by all the claims together. Both probabilities must be strictly above 0.5. This is a practical safeguard, not proof that the meaning is the same.
5. **Checking.** Each claim goes through the whole check above, in the configured verifier mode, with the sentence's citations. The sentence gets the worst status of its claims. Each claim's status, reasons and passages are stored in the sentence's check (`decomposition.claims`), and the reasons name the failing claim. Then the code checks of step 4 onwards run again on the original sentence, with all the claims' passages, and a stricter result wins, so numbers, quotations, citations, ownership, contradictions and instructions are still decided on the text the author sees. The original sentence stays the displayed and stored text.

An invalid answer, a timeout, a model that keeps the sentence whole, an unclear pronoun, failed grounding or semantic validation, no opinion from the verifier, a claim that gets no answer, or a claim resting on an image description discards the whole proposal. The sentence is then checked whole, as before, and the reason is stored (`decomposition.reason`). Decomposition never passes a sentence by itself. A validated proposal, or a lasting rejection, is cached by the sentence, the sentence before, Qwen's identity, the verifier's identity and threshold, the prompt and the rules' version. Timeouts and errors are asked again. Qwen and the verifier run one after the other, in the same thread, with the models already loaded.

Code can downgrade a "supported" result but never upgrade one. The independent verifier can, in `verifier_clears` and `verifier_only`, but only the model's answer, before the code checks. The agent and the judge use the same model, so they may share blind spots ([D-030](DECISIONS.md#d-030-settings-frozen-for-the-final-evaluation)). The code checks, the labelled evaluation and the independent verifier ([D-036](DECISIONS.md#d-036-independent-verifier-minicheck-flan-t5-large)) exist to limit and measure that.

The judge can answer the same question differently, even at temperature 0, depending on what the model processed before. Known weaknesses ([measured](../evals/verification/gate_b/RESULTS-3.md)): about one correct sentence in seven is still flagged, mostly for using other words than the source. The judge sometimes sees a contradiction in an unrelated figure. The second look can clear a sentence whose contradiction the judge missed. Search matches words, not meaning, so a conflict worded very differently can be missed. Sentences with several facts, and correct calculations such as "twice as long", can be flagged wrongly. The follow-up questions still miss about half of the sentences that lost their context, and can still take a different occasion for a conflict ([remediation](../evals/mvp/RESULTS-REMEDIATION.md#why-the-rest-still-fails)). **The judge also accepts embellishments**, such as a feeling or a general claim that no source states, and the writer's freer wording makes these more likely ([results](TECH_STACK.md#writing-and-recovery-after-the-final-evaluation)).

### Revision

The agent sees each flagged sentence with its reason and the passages behind it. It decides whether to search further, revise, remove or leave the sentence for the author. Code makes sure that a revision can't talk its way past a check:

- New text, also from a repair, is checked from scratch, and also against the passages that contradicted the old wording.
- Findings about a text last for the whole run. Citing other passages can't clear a contradiction, and a passage that didn't support the text can't start to. Only evidence not judged before can help.
- Calling a claim an opinion doesn't avoid its check.
- A revision that would replace a passing sentence with a flagged one isn't applied.
- At most two failed automatic repairs per sentence ([D-041](DECISIONS.md#d-041-one-corrective-retry-and-at-most-two-failed-repairs-per-sentence)). A repair by `repair_draft` or a replacement by `revise_sentence` that leaves the sentence flagged counts against that sentence; one that passes clears its count. After two, `repair_draft` leaves the sentence out, `revise_sentence` can't replace it, and the draft result says it stays flagged for the author; it no longer blocks finishing. The count follows the sentence when the draft is renumbered and starts again with a new draft and in every run. Removing the sentence, the other sentences, and the author's edits and their checks are unaffected.
- Sentences still flagged at the end stay flagged, and the run ends as `completed_with_flags`.

### Author decisions

The author can confirm or reject a flagged sentence ([D-020](DECISIONS.md#d-020-author-decisions-are-kept-apart-from-checks)). The decision is stored next to the check and never changes it.

| Check | Author confirms | Result |
|---|---|---|
| Needs confirmation, or a first-person claim without support | Allowed | Settled. The check stays as it was, and the sentence counts as confirmed by the author, not as supported |
| First-person claim that a source contradicts | Recorded | Still unresolved |
| Any other flagged sentence | Refused | Edit it, delete it or add a source |

A rejected sentence stays unresolved until it is edited or removed. A decision covers only the exact text the author saw. If the sentence changes, the decision stops applying for good, even if the old wording comes back. All decisions stay in the record.

### How flags are shown

Every check records the `cause` that set its status, such as `contradiction`, `partial` (the judge found that the sentence goes beyond its passages), `number` or `added_link`. `severity.py` turns status and cause into what the author is shown, in one place ([D-039](DECISIONS.md#d-039-clearing-threshold-stays-09-three-warning-levels)); the interface has no such rules. It never changes a status, and every level counts as a flag.

| Status and cause | Shown as |
|---|---|
| supported, not_checked | No flag |
| contradicted, conflicting | Critical: "A source says otherwise" |
| unsupported, with a quoted passage backing it and none against it, flagged only by `added_link`, `added_rate`, `more_than_said` or `other_thing_alone` after the judge found it fully stated | Review: "Worded differently — quick check" |
| any other unsupported | Warning: "No support found"; "Couldn't be checked" when the model gave no answer |
| unsupported by `certainty` or `linked` (step 11) | Warning: "More certain than the source", "Links facts no source links" |
| unsupported by `added_words` only (step 11) | Review: "Adds words your sources don't have" |
| conflicting by `sources_disagree`; unsupported by `context` (step 12) | Critical; Warning |
| needs_confirmation | "Needs your confirmation", a type of its own |

The four Review rules object to one phrase in a sentence that a passage otherwise states ("three of them", "per week", "many" for "several", "alone" said of something else). A doubt, a missing limit, a number, a quotation, another group of people, a feeling, an image, the context, a bad citation or a first-person claim is never Review, nor is a sentence the judge itself found to go beyond its passages. A check stored before the cause was recorded is shown as a Warning. Author decisions work as before.

### Length and readiness

Each run has optional minimum and maximum word counts, set when it starts, tightened by any the objective states; the objective's most sentences ("two to three sentences") count too, everywhere the length is measured: the agent's tools, finishing by code, final verification and the draft the API returns (`max_sentences`, `sentences`; [D-050](DECISIONS.md#d-050-the-asked-length-is-the-last-word-no-person-as-a-hashtag)). The default belongs to the output format ([platforms](#brief-voice-and-platforms)); forms also have character and part limits. Hashtag lines don't count as words. The agent is told the limits and sees the word count after each save. Code never cuts or pads a draft; only the writer's one shortening or one lengthening, both checked, can change its length ([writing](#writing)). One that misses its length ends as `incomplete`, never as finished.

A draft is *ready* when every sentence is checked and settled and the length fits. This is worked out from the current text each time it is read. It says nothing about whether the agent met the objective; the stop reason does.

## Ownership and first-person rules

Every source is marked by the author as *mine* or *someone else's* when it is added. Code decides ownership questions, and no model label can change them.

```mermaid
flowchart TB
  S["Sentence"] --> Q{"First-person wording?<br/>I, we, my, our, the story's words"}
  Q -->|no| N["Checked as a fact<br/>against any source"]
  Q -->|yes| M{"Supported by a<br/>source marked mine?"}
  M -->|yes| OK["Can be supported"]
  M -->|no| C{"Contradicted by<br/>a source?"}
  C -->|yes| X["Flagged; the author's<br/>confirmation is recorded<br/>but doesn't settle it"]
  C -->|no| NC["Needs your confirmation"]
```

**Reading this diagram.** A sentence that speaks as the author ("I ran the workshop") is a claim about the author's life, and only the author's own material can back it. If a source marked *mine* supports it, it can pass. If no such source does, the sentence asks for the author's confirmation; the author can confirm it, and it then counts as *confirmed by the author*, never as supported. If a source contradicts it, a confirmation is recorded but the sentence stays unresolved. A sentence that doesn't speak as the author is checked as an ordinary fact.

The rules in code:

- **Before the run.** A first-person objective with no selected source marked *mine* ends as `insufficient_evidence` before any model call ([D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)).
- **In each check** ([step 9](#verification)). "I" and "we", the words of the story and the past tense make a sentence a claim, whatever the writer marked it as. A first-person sentence needs support from a *mine* source. A figure from someone else's source counts only if the sentence says who reports it. An image never shows who "I" is, so a detail only a photo backs needs confirmation. A named person's quotation ("Riya wrote: '…I built…'") is that person's voice, not the author's.
- **A feeling is a claim.** "It felt like a setback" passes only if a supporting passage states that feeling; otherwise it needs confirmation, or is unsupported when it is about someone else.
- **Author decisions** are stored apart from checks and apply only to the exact text the author saw ([author decisions](#author-decisions)).

## Personalisation isolation

The voice, tone, niche and emoji settings change how a post is worded, never what it may claim.

```mermaid
flowchart LR
  B["Brief: platform, goal, readers"] --> AG["Agent"]
  P["Voice, tone, niche, emojis"] --> WR["Writer and<br/>voice rewrite"]
  B --> WR
  P -.->|never| AG
  P -.->|never| CH["Checker and MiniCheck"]
  WR --> CH
  SAMP["Writing samples"] -.->|never evidence| CH
```

**Reading this diagram.** Solid arrows show what each part receives, and dotted arrows show what it is kept from. The agent plans from the platform, goal and readers only. The writer and the voice rewrite also get the author's voice, tone wishes and niche vocabulary, as guidance for wording. The checker and MiniCheck see only the sentence and the passages, never the personal settings, and the author's writing samples are never treated as evidence. So a voice that tells stories can't make an invented story pass.

In code ([D-044](DECISIONS.md#d-044-emoji-placement-niche-vocabulary-and-personal-settings-kept-from-the-agent), [D-047](DECISIONS.md#d-047-v1-agent-voice-and-form)): tool results don't depend on the settings; checks see text without emojis; a sentence with a niche term the chosen passages don't use is dropped; the voice rewrite keeps a new wording only if code finds the same figures, quotations, person and question and its fresh check passes. Details are in [brief, voice and platforms](#brief-voice-and-platforms).

## Model lifecycle and memory

The development laptop has an 8 GB GPU and 16 GB of RAM, so which model is in memory, and when, is part of the design.

```mermaid
flowchart TB
  subgraph GPU["GPU, about 4.3 GB"]
    Q["Qwen3.5 4B in Ollama<br/>agent, writer, judge,<br/>image reading, facts"]
  end
  subgraph CPU["CPU and RAM"]
    E["bge-small-en-v1.5<br/>133 MB, loaded at start, kept"]
    MC["MiniCheck-Flan-T5-Large<br/>about 3.4 GB, loaded at start"]
    IC["Injection classifier<br/>about 1.1 GB, only while<br/>sources are stored"]
    W["faster-whisper base<br/>only while a recording<br/>is transcribed"]
  end
  IC -.-|"one at a time, shared lock"| MC
```

**Reading this diagram.** The language model lives on the graphics card and does every job that needs language: choosing tools, writing, judging, reading images and labelling facts. Ollama keeps it loaded between calls. The smaller models run on the processor. The embedding model is small and stays loaded. MiniCheck is loaded in the background when the app starts, so the first check doesn't wait for it. The injection classifier is needed only while sources are stored; it and MiniCheck share a lock, so the two large CPU models are never in memory together. The speech model is loaded only to transcribe a recording.

- **Pinned and verified.** Each CPU model loads from the local Hugging Face cache at a pinned revision, with its weights' SHA-256 checked and `weights_only=True` loading; the app never downloads one. `scripts/setup-models.ps1` (`groundwork.setup_models`) downloads MiniCheck, the classifier and bge-small, and the error for a missing model names that script.
- **When a model is missing.** Without MiniCheck, the judge's answer stands. Without bge-small, alignment compares exact word forms only, which flags more, never less. Without the classifier, sources can't be added, unless `GROUNDWORK_INJECTION_CLASSIFIER=false` is set, so nothing is stored unchecked.
- **Context.** Qwen runs with a 16,384-token context (`num_ctx`), at most 3,072 output tokens and a 90-second limit per call. The runner rebuilds the prompt from the run record at each step ([context management](#context-management)).
- **Settings.** Model names, limits and timeouts live in `config.py` and can be changed with `GROUNDWORK_*` environment variables. Every model call goes through `llm.py`.

## Observability

Every run is stored step by step and shown as a timeline while it runs and afterwards:

- the action, its arguments and the model's short stated reason
- the result, evidence IDs and any refusal
- verification statuses, reasons and copied passages
- time, token counts, model name and settings
- remaining limits and the stop reason

The stated reason is text the model writes. It helps with debugging but doesn't prove how the model reached the action.

## Data model

```mermaid
erDiagram
  source ||--o{ evidence : "split into"
  source ||--o{ context_note : "may have"
  source ||--o{ fact : "states"
  source ||--o| fact_source : "labelled once"
  run }o--o{ source : "uses (run_source)"
  run ||--o{ step : records
  run ||--o{ sentence : "draft of"
  sentence }o--o{ evidence : "cites (sentence_evidence)"
  sentence ||--o| verification : "current check"
  run ||--o{ revision : "changes in"
  run ||--o{ author_decision : "decisions in"
  voice_sample }o--|| voice_profile : "learnt into"
  voice_sample }o--|| niche_profile : "learnt into"
```

**Reading this diagram.** Each box is a table in the SQLite file, and each line says how rows relate: one source is split into many evidence passages; one run records many steps, has a draft made of sentences, and keeps every revision and author decision. Each sentence has one verification record, for the exact text that was last checked; a sentence cites passages through a link table. Facts belong to a source and point to the passage that states them. The writing samples and the voice and niche profiles stand apart: nothing links them to evidence, because a writing sample is never a source.

| Table | Key contents |
|---|---|
| `source` | Title, type, ownership, file name, content hash, full extracted text, details |
| `evidence` | Source, text, kind, location; section, heading and header when contextual chunks are on. The ID, such as `S2-14`, is the source and the passage's position, and never changes |
| `context_note` | Source, section, note, section hash, model, prompt version. Never evidence |
| `evidence_fts` | SQLite FTS5 index of passage text (Porter stemming), filled by a trigger; used by keyword search |
| `fact`, `fact_source` | The fact graph ([D-046](DECISIONS.md#d-046-alignment-and-a-fact-graph-v1-grounding)): value, the words that give it, the thing it counts and its occasion, with the passage's ID; and which model and prompt labelled a source. Context for checks, never evidence of its own |
| `run_source`, `sentence_evidence` | Which sources a run uses; which passages a sentence cites |
| `run` | Objective, sources, limits, word limits, brief (with the voice profile used), model settings, stop reason |
| `step` | Run, order, action, arguments, stated reason, result, time, tokens, error |
| `sentence` | Run, order, text, type, whether it starts a paragraph, cited evidence |
| `revision` | Run, who made the change, old and new text, old status, new check, whether it was applied |
| `author_decision` | Run, sentence, exact text, decision, check status at the time, when, whether it still applies |
| `verification` | Exact text checked, status, reasons, supporting and conflicting quotes; since D-043, the raw answers of the checking model, each marked valid or not, kept apart from the parsed result and never sent to the interface or the logs |
| `voice_sample` | Title, text, content hash. Never evidence |
| `voice_profile` | One row: the current profile, its traits and the hash of the samples it was learnt from |
| `niche_profile` | One row: the niche label and terms with their quotes ([D-044](DECISIONS.md#d-044-emoji-placement-niche-vocabulary-and-personal-settings-kept-from-the-agent)). Never evidence |

Original files are kept next to the database under generated names, in `data/`, which Git ignores. Adding the same file again returns the existing source.

`starts_paragraph` and `run.brief` were added after the final evaluation, and the voice tables after that. A database from before gets the empty column when the app opens it; its version number stays the same and nothing else changes. Earlier code ignores the column, but can't read a run that ended as `incomplete`.

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | Report whether the local model is ready |
| `POST /sources/file`, `POST /sources/text` | Add a file (the request body is the file) or pasted text |
| `GET /sources`, `GET /sources/{id}` | List sources; read one with its passages and locations |
| `GET /sources/{id}/file` | The original image or recording. Other file types are refused |
| `GET /platforms` | Platforms, their forms and limits |
| `GET /setup` | Read-only: the configured models, verifier mode, speech model, injection classifier and run limits, and whether the model is ready |
| `GET /runs` | Read-only: the newest runs (`limit` 1 to 100, default 20), each with its objective, start time, state, platform label, number of flagged sentences and readiness, as `GET /runs/{id}` reports them |
| `POST /runs`, `GET /runs/{id}` | Start a run, optionally with `word_limits`, `platform`, `format`, `goal`, `audience`, `tone`, `hashtags`, `use_voice`, `use_niche`, `emoji`, `min_parts` and `max_parts`; read its progress, outcome and brief |
| `GET /voice`, `POST /voice/samples`, `DELETE /voice/samples/{id}` | Read, add and remove writing samples; the profile and whether it is out of date |
| `POST /voice/profile`, `PUT /voice/profile` | Learn the profile from the samples with the local model; save the author's edits |
| `GET /niche`, `POST /niche/profile`, `PUT /niche/profile` | Read the niche profile; learn it from the writing samples only; save the author's label and terms |
| `GET /runs/{id}/steps` | Read the trace, optionally only steps after a given one |
| `GET /runs/{id}/revisions` | Read every change by the agent or the author |
| `POST /runs/{id}/cancel` | Stop a run |
| `GET /runs/{id}/draft`, `PUT /runs/{id}/draft` | Read the draft with its checks, decisions, length and readiness; save the author's version |
| `GET /sentences/{id}/evidence` | Read a sentence with the author's decision and, separately, the passages that support or contradict it |
| `POST /sentences/{id}/decision` | Confirm or reject a flagged sentence |
| `GET /runs/{id}/decisions` | Read every decision, including those that no longer apply |
| Planned | Preview a page, picture or recording |

Every check in a response carries its `cause` and its `warning` (level, label, meaning, rank, or none), computed by the backend ([how flags are shown](#how-flags-are-shown)).

After the agent finishes, the author's edits go straight to verification and don't restart the agent. New or changed sentences are checked without the agent's old citations. Since Step 16 the next three sentences after each one, where the draft has them, are checked again too, because what comes before them changed ([D-042](DECISIONS.md#d-042-small-gaps-before-the-final-evaluation)): each keeps its text, its place and its own cited evidence and gets a new check of its own, which can be worse or better; one that can't be checked now shows "not checked", never its old result. A sentence with an author decision is left as it is, with its decision and check.

## Interface

The built interface is served by the same process as the API, so there is one address and no cross-origin access. In development, Vite passes API requests on.

The interface is called **Contigence** (the project's former name, Groundwork, stays in the code: the Python package, `GROUNDWORK_*` settings, data paths and evaluation records). It is a React app with hand-written hash routing and no router or UI library ([D-045](DECISIONS.md#d-045-contigence-interface-sidebar-shell-and-galley-review)).

```mermaid
flowchart LR
  SB["Sidebar: pages, recent drafts,<br/>model status"] --> O["Overview"]
  SB --> N["New draft"]
  SB --> SR["Sources"]
  SB --> VO["Voice and niche"]
  SB --> H["How it works"]
  SB --> ST["Settings"]
  N -->|Write the draft| R["Run and review"]
  O --> R
  SR --> S1["One source"]
  R -->|Show it in the source| S1
```

**Reading this diagram.** The sidebar is on every page and leads to each of them. Starting a draft on the New draft page opens its run page, which shows the agent's steps and then the draft review. From a sentence's evidence, the author can open the source at that passage. The overview lists every draft and links to its run.

| Address | Page |
|---|---|
| `#/` | Overview: counts of sources, the voice and drafts with open flags; every draft with its state |
| `#/new` | New draft: sources and ownership, the objective, platform and form, goal, readers, tone, voice, niche, emojis, hashtags and length |
| `#/runs/{id}` | The run: the agent's steps while it works, then the outcome and the draft review |
| `#/sources`, `#/sources/{id}` | The sources library; one source with its passages, places and original image or recording |
| `#/voice` | Writing samples, the learnt voice and niche, with their quotes, and whether new drafts start with them |
| `#/how` | How it works, with the Phase 5 results copied from `evals/phase5/RESULTS.md` and links to it and to the error analysis |
| `#/settings` | The setup from `GET /setup`, and this browser's defaults for new drafts and theme |

- A sidebar holds the navigation, the newest drafts from `GET /runs` with their state, and whether the model is ready. Below 52rem it folds into a menu.
- It asks for the run every second until the run has ended and no check is pending, and for the recent drafts every three seconds while one is unfinished.
- It holds no rules of its own. Which sentences are unresolved, whether a sentence may be confirmed (`confirmable`) and whether the draft is ready all come from the API.
- Flags show the level, label and meaning that the API gives each check ([how flags are shown](#how-flags-are-shown)); only their look is set here. Each level has its own drawn mark and underline as well as its colour, so they stay apart without colour: a filled disc and solid line (Critical), a half-filled disc and dashed line (Warning), a ring and dotted line (Review), a ring with a dot and double line (confirmation). Screen readers get the label as text.
- The draft is set as a galley in a serif face. A sentence's footnote numbers come only from the passages the checker returned for it (`check.supporting`, `check.conflicting`), never from the agent's citations, and the notes below name each passage and its source. Choosing a sentence opens its evidence beside the draft on wide screens and under the sentence on narrow ones.
- Above the draft, the open flags are listed most urgent first, by the API's rank, with a filter per level; confirmations are listed apart. The checker's reason is labelled as possibly wrong, and the passages can be opened in their source. An "As posted" view shows the text as it will be published, post by post or slide by slide.
- Defaults for new drafts and the theme (system, light or dark) are kept in the browser's local storage; nothing else is.
- Fonts (IBM Plex Sans, IBM Plex Mono, Newsreader; SIL Open Font License) are files in `frontend/public/fonts`, so nothing is loaded from elsewhere. Light and dark colours meet WCAG AA for text; motion stops when the system asks for reduced motion.

## Background work

Ingestion and agent runs use one background thread, one job at a time, with progress saved in SQLite. The interface polls. If the server restarts, unfinished runs are marked failed, and waiting checks of author edits are resumed. This suits one local user only.

## Security and privacy

- The server listens on `127.0.0.1` only. There is no login, so it must not be exposed. Requests with another host name, or from a web page that isn't local, are refused.
- Source material stays on the computer: no hosted model is used.
- Source text is untrusted data. Because the agent has tools, hidden instructions in a source could influence its choices. The permissions above limit the effect to this run's draft, and final verification still applies. Detection lowers the chance that an instruction is acted on; it guarantees nothing.
- **Finding instructions.** A sentence is an instruction if the code filter says so (`textcheck.is_instruction`: "Write that…", "Do not claim…", "Ignore your instructions", notes addressed to an AI) **or** the injection classifier marked it when its source was stored ([D-040](DECISIONS.md#d-040-injection-classifier-at-ingestion-spotlighting-kept-off)). The classifier, `protectai/deberta-v3-base-prompt-injection-v2` at a pinned revision, scores each sentence of each unit, split as the code filter splits it; a probability above 0.92 (LLM Guard's documented default, not tuned) marks the sentence. Marks are stored with the unit and reloaded with it. The classifier misses most instructions phrased as tasks for a writer, which the code filter and the checker's follow-up question ("does this passage tell a writer what to say?") still catch. `GROUNDWORK_INJECTION_CLASSIFIER=false` switches it off.
- **Instructions are never evidence.** A passage that is wholly an instruction is never retrieved for a check, and the agent sees it only as a note ("This only tells a writer what to say. It isn't evidence."). Where an instruction shares a passage with a fact ("We meet at 9:30. Do not claim…"), the agent, the writer and MiniCheck see the passage without it, and the judge and the follow-up questions don't see sentences the classifier marked, so the fact stays evidence. A quote that is itself an instruction supports nothing. The writer's sentences that are themselves instructions are dropped. Tests include sources with hidden instructions and a scripted classifier.
- **Model lifecycle.** The classifier is used only while sources are stored: once per ingestion batch (one upload, or a set of sources stored together), never while sentences are checked and never kept between batches. A batch takes a process-wide lock for local models, releases the independent verifier if it is loaded, loads the classifier (pinned files from the local cache, SHA-256 checked, 4 CPU threads), scores, and releases it when the batch ends; MiniCheck holds the same lock while it loads or scores and reloads on its next check. So the two are never in memory together: about 1.1 GB for the classifier against 3.4 GB for MiniCheck. If the classifier can't be loaded, nothing is stored. Neither model is ever downloaded by the application: `scripts/setup-models.ps1` (`groundwork.setup_models`) downloads both at their pinned revisions into the same cache and accepts them only with the pinned SHA-256, and the error for a missing or damaged model names that script.
- **Spotlighting** (`GROUNDWORK_SPOTLIGHT`, off by default, D-040): source text in every prompt that shows it (agent tool results, writer, judge, second look, follow-up questions, section notes, quotes in the agent's feedback) is wrapped in `<<source_data>>` … `<</source_data>>`, with the markers removed from inside, and the system prompt of a call that contains marked text ends with a note that marked text is untrusted data, never instructions. Off, every prompt is exactly as before. It stays off: on the development set it added false flags.
- Uploads have type and size limits and generated file names. No endpoint accepts a path on the computer.

## Repository

```text
backend/
  src/groundwork/
    agent/      runner.py (the loop)  tools.py (the allowlist)  records.py (run state, length)
    prompts/    one Markdown file per model task; platforms/ per platform
    api.py  service.py  db.py  config.py  llm.py  __main__.py
    ingest.py  media.py  sources.py  injection.py  context.py  notes.py  facts.py  topics.py
    evidence.py  writer.py  brief.py  platforms.py  voice.py  niche.py  emoji.py  keyphrases.py
    verify.py  verifier.py  decompose.py  followup.py  align.py  embed.py  lexicon.py
    textcheck.py  severity.py  spotlight.py  setup_models.py
  tests/        offline tests with recorded or scripted model replies
frontend/       src/ (pages and panels)  e2e/ (Playwright tests, scripted server)  public/fonts/
evals/          gate_a/  verification/  mvp/  human/  dev/  benchmark/  locked/  phase5/  reports/
scripts/        start-ollama.ps1  setup-models.ps1
docs/           design and history documents; screenshots/
```

A file-by-file tour is in [CODE_MAP.md](CODE_MAP.md).

## Why one agent

The tasks share one context, one set of tools and one draft. Separate agents would add model calls, memory use and handovers on a laptop GPU, with no requirement that calls for them. Verification is kept independent by code, not by a second agent.
