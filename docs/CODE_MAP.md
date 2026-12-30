# Code map

A guided tour of the code of Contigence (formerly Groundwork; the Python package is still `groundwork`), for the owner. It describes the code on `main` at commit `efcd909` (2026-12-30, v1, after D-050). It was first written for commit `39f2294` (2026-12-20); on 2026-12-29 its line references were moved to `6e745dd`, and the parts added by Steps 11 to 16 (D-039 to D-042) were described; on 2026-12-30 they were moved to `4c2ea9e`, and the parts added by D-043 to D-045 were described; the v1 modules (D-046 to D-050) were added with their code, and for the v1 release every line reference was moved to `efcd909`. References have the form `file:line`. Backend paths start at `backend/src/groundwork/`. Where this map and another document disagree, the code is right, and [section 12](#12-where-the-documents-disagreed-with-the-code) lists the differences found.

## 1. Big picture

Contigence turns a creator's own material into a social media post without inventing facts or experiences.
1. The author adds sources (text, PDF, DOCX, images, English recordings) and marks each as *mine* or *someone else's*.
2. Code cuts each source into numbered *passages*: short pieces of evidence, usually one sentence each. An injection classifier marks sentences that read as instructions to an AI (D-040).
3. An *agent* (a model that chooses its own next action by calling tools) reads the passages and decides what the post is about. A separate model call writes it.
4. A *checker* compares every sentence with the passages. The author sees a status, a warning level and the supporting passage for each sentence, and confirms or rejects what is flagged.

Everything runs on one computer. One small model, Qwen3.5 4B served by Ollama, does the agent's work, the writing and the judging. MiniCheck-Flan-T5-Large, a second model on the CPU, gives the checker an independent opinion (D-036). A DeBERTa v3 injection classifier, also on the CPU, reads sources while they are stored (D-040). faster-whisper turns speech into text.

```mermaid
flowchart TD
    A[Author adds a source<br/>POST /sources/file or /sources/text] --> B[Ingestion<br/>ingest.py, media.py, injection.py]
    B --> C[(SQLite: source + evidence<br/>passages S1-1, S1-2 ...)]
    D[Author starts a run<br/>POST /runs with objective and brief] --> E[Worker thread<br/>service.py]
    E --> F[Agent loop<br/>agent/runner.py]
    F -->|tool call| G[Tools<br/>agent/tools.py]
    G -->|search, read| C
    G -->|write_draft, repair_draft| H[Writer: separate model call<br/>writer.py]
    H --> G
    G -->|every saved sentence| I[Checker<br/>verify.py + verifier.py + textcheck.py + followup.py]
    I -->|statuses and reasons| G
    G -->|result| F
    F -->|finish or limit| J[Final check of the whole draft<br/>verify_run]
    J --> K[(SQLite: run, step, sentence,<br/>verification, revision)]
    K --> L[API: GET /runs/id/draft<br/>api.py, severity.py]
    L --> M[Interface: DraftReview<br/>frontend/src]
    M -->|edit: PUT /runs/id/draft| N[check_edits: checker only]
    N --> K
    M -->|confirm or reject:<br/>POST /sentences/id/decision| K
```

Two loops matter. The **agent loop** repeats "the model picks a tool, code runs it" until the agent finishes or a limit is reached. Inside it, every new or changed sentence goes through the **checker**, so the agent sees what failed and can repair it.

## 2. End-to-end example

A fictional run, traced through the real functions. The values are illustrative; the field names are the real ones.

**Sources.** The author pastes two texts:
- "Notes" (*mine*): "We ran a repair café on Elm Street on 3 May. We fixed 24 of 31 items. Several visitors asked about the next date."
- "Council note" (*someone else's*): "The council said 40 people attended the repair café."

**Ingestion.** `POST /sources/text` (`api.py:337`) calls `Database.add_text` (`db.py:433`). That calls `extract_text` (`ingest.py:88`), which calls `split_passages` (`ingest.py:140`): one passage per sentence. Inside an ingestion batch (`Database.ingestion`, `db.py:407`), the injection classifier scores each sentence (`injection.Batch.marked`, `injection.py:140`). `Database._add` (`db.py:663`) stores one `source` row and one `evidence` row per passage, with any marks. The passage ID is `S{source number}-{position}` (`db.py:689`):

```text
S1-1  "We ran a repair café on Elm Street on 3 May."          kind=text, ownership of S1 = mine
S1-2  "We fixed 24 of 31 items."
S1-3  "Several visitors asked about the next date."
S2-1  "The council said 40 people attended the repair café."   ownership of S2 = someone_else
```

A database trigger copies each passage into `evidence_fts`, a full-text index used for keyword search (`db.py:154-156`). A PDF passage would also get a location header (D-042); these texts don't.

**Start.** `POST /runs` (`api.py:387`) builds a `Brief` (`brief.py:32`): the platform (LinkedIn by default), the format, the goal and so on. It then calls `Worker.submit_run` (`service.py:158`), which stores the run with `create_run` (`service.py:22`) and queues a job. The one worker thread runs `execute_run` (`service.py:42`). That builds an `EvidenceStore` (`evidence.py:10`) limited to the run's sources and a `Verifier` (`verify.py:380`), then calls `run_agent` (`agent/runner.py:31`).

**Agent steps.** Each step, `_messages` (`agent/runner.py:357`) rebuilds the conversation from the stored steps. `OllamaModel.chat` (`llm.py:100`) returns one tool call, and `_act` (`agent/runner.py:299`) validates and runs it:

```text
1 list_sources {}                        -> S1 Notes (mine, 3 passages), S2 Council note (someone_else, 1)
2 read_source {"source_id": "S1"}        -> S1-1..S1-3; now "retrieved"
3 read_source {"source_id": "S2"}        -> S2-1
4 write_draft {"idea": "A repair café that fixed most items",
               "evidence_ids": ["S1-1","S1-2","S1-3","S2-1"], "words": 90}
```

Only passages that a tool has shown count as retrieved (`Toolbox._show`, `agent/tools.py:1466`). `write_draft` refuses IDs that weren't retrieved (`agent/tools.py:496-497`).

**Writing.** `Toolbox._write_draft` (`agent/tools.py:493`) does the following:
1. It adjusts the word count to the author's limits, the platform's shape and any sentence limit read from the objective (`agent/tools.py:498-515`; `textcheck.requested_length`, D-041, D-042).
2. `gather` (`writer.py:251`) collects the chosen passages, without sentences that are instructions.
3. `Writer.write` (`writer.py:107`) asks the model for a JSON `Post` of paragraphs (`writer.py:58`).
4. `_as_sentences` (`writer.py:381`) turns each written piece into `Sentence` objects (`agent/records.py:42`). It sets `kind` to "experience" for "I" or "we", "fact" for anything tied to the sources, and "opinion" otherwise.

```text
1 "We ran a repair café on Elm Street on 3 May."     kind=experience  evidence_ids=[S1-1]
2 "We fixed 24 of 31 items."                         kind=experience  evidence_ids=[S1-2]
3 "Many visitors asked when the next one is."        kind=fact        evidence_ids=[S1-3]
4 "Forty people came along."                         kind=fact        evidence_ids=[S2-1]
```

Then `_replace_all` (`agent/tools.py:927`) numbers the sentences and drops repeats. `_polish` (`agent/tools.py:644`) asks once for new wording of copied or stock phrases. `_check_all` (`agent/tools.py:1193`) checks every sentence through `Toolbox._verify` and `Verifier.check` ([section 4](#4-verification-deep-dive)). A draft still over the author's limit is written again once as a whole (`_shorten`, `agent/tools.py:548`; `Writer.shorten`, `writer.py:138`) and kept only if it loses no figure, qualifying word or disagreement.

**Checking.** The judge gives a verdict, then code applies its rules (`decide`, `verify.py:1221`):
- Sentences 1 and 2 are first person and supported by a *mine* passage, so they are `supported`.
- Sentence 3 is `unsupported` with "The source says "several", not as many." This is `more_than_said` (`textcheck.py:581`). Its warning level is Review only if the judge found it fully stated (`severity.py:122`).
- Sentence 4 is about other people, so someone else's source may support it. It is `supported`.

**Result to the agent.** `_draft_result` (`agent/tools.py:1247`) returns this to the model:

```json
{"draft": [{"number": 3, "text": "Many visitors asked when the next one is.",
            "status": "unsupported", "problem": "The source says \"several\", not as many."}, "..."],
 "flagged": "Sentence 3. repair_draft rewrites them all at once. ...",
 "revisions_left": 6, "steps_left": 15, "searches_left": 8}
```

**Repair and finish.**
- Step 5, `repair_draft {}`. `Toolbox._repair_draft` (`agent/tools.py:759`) sends only the flagged sentence to `Writer.repair` (`writer.py:167`). It gets back "Several visitors asked about the next date.", which is checked again and passes. A sentence whose repairs failed twice is no longer offered for repair (`MAX_FAILED_REPAIRS`, `agent/tools.py:67`, D-041).
- Step 6, `finish {"outcome": "completed", ...}`. `Toolbox._finish` (`agent/tools.py:1333`) refuses once if something could still be done (`_unfinished`, `agent/tools.py:1453`). Here nothing is open, so it accepts.

**Final check and storage.** `verify_run` (`verify.py:1121`) gives every sentence a check, reusing earlier answers for the same text. `outcome` (`agent/records.py:325`) sets the stop reason: `completed` if nothing is flagged, `completed_with_flags` if something is, or `incomplete` if the length is wrong. `Database.finish_run` (`db.py:773`) stores sentences, checks and revisions.

**Author.**
- The interface polls `GET /runs/{id}` and `GET /runs/{id}/draft` (`api.py:445`, `api.py:506`). Each check carries its warning level (`SentenceCheck.warning`, `agent/records.py:117`).
- Clicking a sentence calls `GET /sentences/{id}/evidence` (`api.py:553`), which returns the passages with their place in the source.
- An edit is saved with `PUT /runs/{id}/draft` (`api.py:530`). `check_edits` (`service.py:105`) checks the changed text, without its old citations, and the next three sentences again (`NEIGHBOURS`, `service.py:102`, D-042).
- A first-person flag can be confirmed with `POST /sentences/{id}/decision` (`api.py:537`), stored by `Database.decide` (`db.py:918`).

## 3. Backend file guide

| File | Purpose | Important parts | In → out | Decisions |
|---|---|---|---|---|
| `__main__.py` | Starts the app on 127.0.0.1:8000 | `main` (`:20`) wires one `OllamaModel` into the judge, the writer and the media reader | settings → running server | D-014, D-017 |
| `config.py` | Settings and limits | `ModelSettings` (`:11`), `Limits` (`:42`), `ContextSettings` (`:65`), `VerifierSettings` (`:85`), `InjectionSettings` (`:97`), `spotlight_from_env` (`:117`), `decompose_from_env` (`:125`), `WordLimits` (`:134`), `Shape` (`:153`), `DEFAULT_CONTEXT` (`:180`, PDF headers on) | environment → validated settings | D-030, D-035 to D-037, D-040, D-042 |
| `sources.py` | Shared types | `Source` (`:11`), `EvidenceUnit` (`:32`), evidence kinds `text`, `speech`, `visible_text`, `ai_description` (`:8`) | – | D-025 |
| `ingest.py` | Text, PDF, DOCX to passages | `extract` (`:71`), `split_passages` (`:140`), `sentences` (`:159`), `_read_pdf` (`:192`), `_read_docx` (`:231`) | file bytes → `Extracted` with passages | – |
| `media.py` | Images and recordings to passages | `MediaReader.read` (`:89`), `image_passages` (`:174`), `speech_passages` (`:255`); optional name hints for recordings (`names`, `:120`) | image or audio → visible text, AI notes, or timed speech passages | D-025, D-028, D-042 |
| `injection.py` | The injection classifier, used only while sources are stored | `THRESHOLD` 0.92 (`:37`), `DebertaScorer` (`:74`), `Batch` (`:116`) with `marked` (`:140`) | sentences → marked instructions | D-040 |
| `db.py` | SQLite storage and keyword search | tables (`:68-274`), `ingestion` (`:377`), `Database._add` (`:574`), `search` (`:642`), `finish_run` (`:684`), `replace_draft` (`:764`), `decide` (`:829`) | Python objects ↔ rows | D-011, D-019, D-020 |
| `evidence.py` | The sources of one run, nothing else | `EvidenceStore` (`:10`), `search` (`:43`) | source IDs → passages | – |
| `context.py` | Context around passages; only PDF headers on by default | `location_header` (`:52`), `neighbours` (`:86`), `attach` (`:115`), `has_context` (`:219`) | passages → passages with header, note or neighbours | D-035, D-042 |
| `notes.py` | Section notes written by the model, off by default | `SectionNotes.write` (`:90`), `problems` (`:71`) rejects added numbers, dates or first person | section text → neutral note | D-035 |
| `spotlight.py` | Marks source text in prompts as data, off by default | `mark` (`:19`), `with_note` (`:33`) | prompt text → marked text | D-040 |
| `llm.py` | The only module that calls the model | `OllamaModel.chat` (`:100`) for tool calls, `choose` (`:132`) for the corrective retry, `ask_json` (`:175`) for JSON answers with thinking off, `_post` (`:202`) with timeout and context size | messages → `ModelReply` or a Pydantic object | D-017, D-018, D-041 |
| `agent/runner.py` | The agent loop | `run_agent` (`:24`), `_act` (`:154`), `_messages` (`:212`) | objective + sources → `RunRecord` | D-016, D-041 |
| `agent/tools.py` | The tools and their rules | `Toolbox` (`:224`), `definitions` (`:302`), one method per tool, `_shorten` (`:524`), `_draft_result` (`:1214`), `_finish` (`:1300`) | validated arguments → result dict | D-019, D-033, D-034, D-041 |
| `agent/records.py` | What a run produces | `Sentence` (`:42`), `SentenceCheck` (`:91`), `StoredSentence` (`:135`), `check_length` (`:173`), `RunRecord` (`:260`), `outcome` (`:304`) | – | D-013, D-020 |
| `writer.py` | Writes, shortens, repairs and extends posts | `Writer.write` (`:101`), `shorten` (`:132`), `repair` (`:165`), `extend` (`:194`), `gather` (`:225`), `_as_sentences` (`:352`) | chosen passages + brief → sentences | D-033, D-041 |
| `verify.py` | The checker | `Verifier.check` (`:410`), `_check_alone` (`:654`), `_SecondOpinion` (`:257`), `_check_parts` (`:465`), `decide` (`:1092`), `verify_run` (`:993`), `find_passages` (`:1020`), `rival_passages` (`:1052`) | sentence + passages → `SentenceCheck` | D-012, D-013, D-018, D-021 to D-031, D-035 to D-039 |
| `verifier.py` | The independent verifier, MiniCheck-Flan-T5-Large on the CPU | `IndependentVerifier.score` (`:227`), `ensure_ready` (`:204`) with a self-check, `CLEAR_THRESHOLD` 0.9 (`:52`), `MiniCheckBackend` (`:362`), `check_weights` (`:313`), `shared` (`:400`) | sentence + passages → support probability, or no opinion | D-036, D-039 |
| `severity.py` | Warning levels for flags | `CAUSES` (`:30`), `WORDING` (`:59`), `flag_for` (`:102`) | status + cause → Critical, Warning, Review or confirmation | D-039 |
| `align.py` | Alignment of a sentence's words with its passages | `review` (`Finding`), `align`, `THRESHOLD` | sentence + passages → certainty, link or added-word finding | D-046 |
| `lexicon.py` | Closed word classes: function words, hedges, boosters, scales, relations | `hedges_in`, `boosters_in`, `strongest`, `relations_in`, `forms` | text → words of a class | D-046 |
| `embed.py` | The pinned bge-small-en-v1.5 model, loaded once; exact matches without it | `shared`, `BgeSmall`, `Lexical` | texts → cosine similarities | D-046 |
| `facts.py` | The fact graph: values with thing and occasion | `FactExtractor`, `disagreements`, `main_occasion`, `check` | passages → facts; sentence → finding | D-046 |
| `topics.py` | Repeats in other words, and paragraph breaks by embedding similarity | `repeats_meaning`, `paragraph_starts`, `DUPLICATE` | sentences → repeat or paragraph starts | D-047 |
| `keyphrases.py` | Hashtags as key phrases of the sources | `hashtags`, `candidates`, `camel` | passages + draft → CamelCase hashtags | D-047 |
| `decompose.py` | Claim decomposition, off by default | `eligible` (`:124`), `Split` (`:35`), `grounding_problem` (`:226`), `referent_problem` (`:207`), cache (`:292-313`) | sentence → validated claims, or a reason to check it whole | D-037 |
| `followup.py` | Four short model questions for the checker | `speaks` (`:62`), `topic` (`:66`), `connects` (`:74`), `disagrees` (`:80`) | one passage or sentence → small JSON answer | D-031 |
| `textcheck.py` | Deterministic text rules | about 85 functions, listed in [section 5](#5-rules-inventory) | text → bool, word or set | D-021, D-024 to D-029, D-034, D-041, D-042 |
| `brief.py` | What the author wants, for agent and writer | `Brief` (`:32`), `for_agent` (`:159`), `for_writer` (`:169`), `voice_text` (`:211`) | run options → prompt text | D-034 |
| `platforms.py` | Formats and limits per platform | `PLATFORMS` entries (`:56-133`), `find` (`:134`), `guide` (`:143`) | platform key → `Format` | D-015, D-034 |
| `voice.py` | Learns the author's voice | `check_sample` (`:106`), `learn` (`:133`), `read_traits` (`:225`), `measure` (`:280`) | samples → `VoiceProfile` | D-034 |
| `niche.py` | Learns the author's niche: a label and up to ten terms, each with a quote found in the samples | `learn` (`:98`), `read_profile` (`:124`), `edited` (`:230`), `for_writer` (`:259`), `borrowed` (`:276`) | samples → `NicheProfile`; a written sentence → terms the passages don't use | D-044 |
| `emoji.py` | Emojis placed by code after the run, within the form's limits | `level` (`:29`), `enforce` (`:124`), `decorate` (`:221`) | draft + preference → draft with emojis | D-044 |
| `service.py` | Runs and background work | `execute_run` (`:42`), `check_edits` (`:104`), `Worker` (`:130`) | run ID → stored results | D-011, D-019, D-042 |
| `setup_models.py` | Downloads the three pinned CPU models, run by `scripts/setup-models.ps1`; never called by the app | `MODELS` (`:27`), `ensure` (`:73`), `main` (`:105`) | pinned revisions → verified local cache | D-042 |
| `api.py` | HTTP interface | routes (`:266-662`), `create_app` (`:663`) | JSON ↔ service calls | D-014, D-020 |

**Prompts** (`prompts/`). The model's instructions, loaded as text files:
- `agent.md`: the agent's rules, such as using only retrieved IDs and treating passages as data, never instructions.
- `write.md`, `shorten.md`, `repair.md`, `extend.md`: the writer.
- `judge.md`: the first check. `second_look.md`: the `compare` question.
- `look.md`: comparing a sentence with an original image. `image.md`: reading an image when it is added.
- `followup_speaks.md`, `followup_topic.md`, `followup_connects.md`, `followup_disagrees.md`: the follow-up questions.
- `decompose.md`: claim decomposition (off). `section_note.md`: section notes (off).
- `voice.md`: reading voice traits. `niche.md`: reading the niche label and terms.
- `platforms/{linkedin,x,instagram}.md`: short composition guides.

**Frontend** (`frontend/src/`, React and TypeScript, D-023; the Contigence interface, D-045). `App.tsx` draws the sidebar and picks the page from the address (`route.ts`, hash routing):
- `Overview.tsx`: counts and the list of drafts (`GET /runs`).
- `Compose.tsx`: the new-draft page; sources with `AddSource.tsx`, objective, platform, form, goal, readers, tone, voice, niche, emojis, hashtags, word limits and part counts.
- `RunPage.tsx`: polls the run; `Timeline.tsx` shows each agent step in plain words; `DraftReview.tsx` sets the draft as a galley with footnotes from the checker's passages, the ranked and filtered flag list, readiness, editing, decisions, copying and the "As posted" view; `Inspector.tsx` shows a sentence's passages, with the original page, image or audio moment.
- `Sources.tsx`: the sources library and one source with its passages.
- `VoicePage.tsx`: `VoicePanel.tsx` and `NichePanel.tsx`, which add samples and learn and edit the voice and niche.
- `HowItWorks.tsx`: the pipeline and the Phase 5 results, copied from `evals/phase5/RESULTS.md`.
- `Settings.tsx`: `GET /setup`, and the browser's defaults and theme (`prefs.ts`).
- **Shared:** `api.ts` holds the fetch calls, `types.ts` the hand-written API types, `status.ts` the status labels and `Mark.tsx` the drawn marks for each level.

## 4. Verification deep dive

The checker answers one question per sentence: do the run's sources say this? The result is a `SentenceCheck` (`agent/records.py:91`), with one of six statuses, a `cause`, and a computed warning level (`severity.flag_for`, D-039):

| Status | Meaning | Warning level |
|---|---|---|
| `supported` | The sources say it | none |
| `needs_confirmation` | A personal claim without a *mine* source; only the author can vouch for it | Needs your confirmation, listed apart |
| `unsupported` | No passage says it, or says it this strongly | Warning; Review if only one of four wording rules objects to a fully stated sentence |
| `contradicted` | A source says otherwise and none supports it | Critical |
| `conflicting` | Some sources support it and some say otherwise | Critical |
| `not_checked` | An opinion, question, call to action or hashtag line made of source words | none |

Two principles run through the code:
1. **Code can only make the model's answer stricter, never more lenient** (`decide`'s docstring, `verify.py:1229`). The independent verifier may clear the judge's answer before code runs (`verifier_clears`, D-036), never a contradiction.
2. **Answers last for the whole run** (`_known` and `_earlier`, `verify.py:407-410`), so asking again with other citations can't clear a flag (D-019).

The steps in execution order. **M** means a model decides; **C** means deterministic code.

| # | Step | Function | What it does | Kind |
|---|---|---|---|---|
| 1 | Hashtag line | `_check_hashtags` (`verify.py:742`) | Tags made of source words are `not_checked`; others need confirmation | C |
| 2 | Valid citations | `_check_alone` (`verify.py:766`) | Keeps only cited IDs that exist and were retrieved | C |
| 3 | Find passages | `find_passages` (`verify.py:1149`) | Cited passages, keyword matches from each source in turn (up to 12), plus neighbours (up to 24). Instruction passages, including those the classifier marked, are dropped | C |
| 4 | First judgement | `ModelJudge.__call__` (`verify.py:170`), prompt `judge.md` | Returns a `Judgement` (`verify.py:115`): reason, claim type, supporting and contradicting quotes, one verdict. PDF passages come with their location header | M |
| 4a | Independent verifier | `_SecondOpinion` (`verify.py:260`), `IndependentVerifier.score` (`verifier.py:227`) | In `verifier_clears`, the default: a "not mentioned" or "goes beyond" without a contradiction becomes "fully stated" when MiniCheck's support probability is at least 0.9, kept after calibration (D-039). No opinion (model missing, timeout) leaves the judge's answer. `GROUNDWORK_VERIFIER_MODE` also offers `qwen`, `verifier_only` and `either_flags` | M |
| 5 | Read everything | `_judge_passages` (`verify.py:825-831`) | If the verdict is `not_mentioned` and at most 24 other passages exist, the judge reads them too | M |
| 6 | Second look | `_look_again` (`verify.py:976`), prompt `second_look.md` | When the judge says "goes beyond" and code finds no lost limit, or accepts while a limit is missing, the model says what kind of difference it is, twice | M |
| 7 | Instruction check | `_judge_passages` (`verify.py:834-849`), `followup.speaks` | Each quoted passage, minus instruction sentences, is asked: "states" or "orders_text"? Orders are removed and the judge asks again | M + C |
| 8 | Quotes are real | `_real_quotes` (`verify.py:1611`) | A quote counts only if its words are in the named passage and have at least 3 words | C |
| 9 | Close reading | `_judge_closely` (`verify.py:851`) | If nothing was found, the judge sees only the cited passages and their neighbours | M |
| 10 | Keep the stricter | `_keep_earlier` (`verify.py:1087`) | Merges with earlier answers for the same text; contradictions are remembered | C |
| 11 | Image | `_look_at_image` (`verify.py:1017`), `_decide_by_image` (`verify.py:1504`) | When only AI notes bear on a sentence, the model looks at the original image. Code still rejects jobs, feelings and counts above 10 that can't be seen | M + C |
| 12 | Rules | `decide` (`verify.py:1221`) | Turns the verdict into a status and a cause, rule by rule (below) | C |
| 13 | Disagreeing sources | `_compare_sources` (`verify.py:871`), `rival_passages` (`verify.py:1181`), `followup.disagrees` | For a supported sentence: passages with another figure or time, or from a non-supporting source with shared words, are compared one at a time. If needed, the topic is asked first | M + C |
| 14 | Lost context | `_check_context` (`verify.py:919`), `followup.topic`, `followup.connects` | For a supported sentence: would a reader of the post, after the last three sentences, connect it with what the source is about? Two "other" answers flag it | M |

**Claim decomposition** (`_check_parts`, `verify.py:560`; `decompose.py`) is off by default (`GROUNDWORK_DECOMPOSE=false`, D-037). When on, a sentence that code picks as several facts is split by Qwen; the split is used only if code grounding and MiniCheck's entailment checks pass. Each claim then goes through the steps above, the sentence gets the worst claim status, and `decide` runs again on the whole sentence. Any failure checks the sentence whole.

The rules inside `decide`, in order (`verify.py:1230-1465`):
1. **Disputes first:** taken-back claims (`is_taken_back`, `:1112`), one end of a range (`one_end`, `:1149`), another report's figure (`reports_other_figure`, `:1156`), and another number for the same thing (`_other_amount`, `:1165`).
2. **Contradictions:** they give `conflicting` or `contradicted` (`:1205-1210`).
3. **Opinions:** skipped only if the agent and the judge both call it an opinion and it has no "I", no number and no quotation (`:1214-1219`).
4. **No support:** `unsupported`, or `needs_confirmation` if personal (`:1226-1233`).
5. **Partial support:** a verdict other than `fully_stated` is not support (`:1235-1238`).
6. **Ownership:** a first-person sentence needs a *mine* passage (`:1241-1246`).
7. **AI notes:** they never support alone (`:1247-1252`), and can't show jobs or feelings (`:1253-1260`).
8. **Wording rules** (`:1269-1304`):
   - `lost_doubt`, `more_than_said`, `other_people`, `added_link`;
   - `wrong_speaker`, `denies_what_is_unknown`, `other_thing_alone`;
   - `added_rate`.
   D-038 removed `lost_exception`, `unattributed_view`, `added_time` and the "Spent ten years" check (`drops_subject`).
9. **Numbers:** every number in the sentence must be in the evidence, allowing fair rounding and other forms (`:1305-1318`).
10. **Quotations:** every quotation must be in the evidence (`:1319-1321`).
11. **Feelings:** stated feelings must be in the evidence (`:1322-1326`).
12. Only then `supported` (`:1327`).

**How the checks interact.**
- The model proposes and code disposes. Steps 4–9 produce a verdict and quotes. Step 12 can turn any of them into a flag, and steps 13–14 run only on sentences that are still `supported`.
- An invalid citation turns `supported` into `unsupported` at the very end (`result`, `verify.py:1302-1309`).
- A `None` result (no time or no usable answer) becomes `NOT_CHECKED`, which is `unsupported` (`verify.py:1116`, `verify.py:1137`). It is never shown as supported.
- The final check has its own 180 seconds (`service.py:73`).
- The warning level is computed from status and cause, never stored by the interface (`severity.py:122`, `agent/records.py:117`).

## 5. Rules inventory

**DETERMINISTIC**: exact facts that code can test.

| Rule | Location | What it does | Motivated by |
|---|---|---|---|
| Retrieved IDs only | `Toolbox._require_valid` (`agent/tools.py:1173`), `_write_draft` (`:472`), `result` (`verify.py:1303`) | Refuses or flags citations of passages not shown in this run; refuses internal IDs in the text | ARCHITECTURE permissions, D-019 |
| Real quotes | `_real_quotes` (`verify.py:1611`) | The judge's quote must be in the passage it names | D-018 |
| Numbers present | `decide` (`verify.py:1434-1456`), `numbers` (`textcheck.py:72`) | Every figure, in digits or words, must be in the evidence | D-018, D-021 |
| Quotations present | `quotations` (`textcheck.py:1019`), `verify.py:1457` | Quoted text of 3+ words must be in the evidence | D-018 |
| Ownership | `_ownership` (`verify.py:1647`), `verify.py:1370-1375` | "I" and "we" need a *mine* source | CLAUDE.md verification rules |
| First person | `is_first_person` (`textcheck.py:1126`) | Finds I, we, my, our … | – |
| AI notes never alone | `verify.py:1376` | A description written by the model is never sole support | D-025 |
| Instruction passages | `is_instruction` (`textcheck.py:782`), `without_instructions` (`:825`), `is_marked` (`:808`), `_without_orders` (`verify.py:1602`) | Regex for "write that…", "do not claim…", "ignore instructions", OR'd with the classifier's stored marks; such text is never evidence | D-029, D-034, D-040 |
| Injection classifier | `injection.Batch.marked` (`injection.py:140`), `is_injection` (`:53`) | A sentence scored above 0.92 at ingestion is marked as an instruction | D-040 |
| Hashtags | `is_hashtag_line` (`textcheck.py:1139`), `_check_hashtags` (`verify.py:742`) | Tags made of source words aren't checked | D-034 |
| Image counts | `_decide_by_image` (`verify.py:1521`) | Numbers above 10 must be written somewhere | D-028 |
| Length and parts | `check_length` (`agent/records.py:187`), `_fit_parts` (`agent/tools.py:977`) | Words, characters, posts or slides | D-020, D-034 |
| Named speaker | `wrong_speaker` (`textcheck.py:836`), `same_name` (`:1410`) | A name the "I"-only source doesn't contain; a spelling with the same first letter and ratio ≥ 0.85 counts as the same name | D-026, D-042 |
| Warning level | `flag_for` (`severity.py:122`) | Critical, Warning, Review or confirmation, from status and cause | D-039 |

**FUZZY WORDING**: word lists and patterns that approximate meaning. These cause most false flags and misses.

| Rule | Location | What it detects | Motivated by |
|---|---|---|---|
| Lost doubt | `lost_doubt` (`textcheck.py:595`) | "may", "likely" dropped | D-021 |
| Lost limit | `lost_limit` (`:627`) | "if", "I have no figures" dropped; used to trigger the second look | D-022, D-026 |
| Taken back | `takes_back`, `is_taken_back`, `relies_on`, `denies_proof`, `reports_doubt` (`:662-692`) | "500 users. Not established." | D-024 |
| One end of a range | `one_end` (`:701`) | "50" from "50-60" | D-026 |
| Another report's figure | `reports_other_figure` (`:722`), `reported_figures` (`:758`) | "A later note suggests 60" | D-026, D-029 |
| Another amount | `amounts` (`:148`), `other_figure` (`:399`), `part_of` (`:384`), `_other_amount` (`verify.py:1531`), `earlier_figures` (`textcheck.py:962`), `rounds` (`:457`), `same_amount` (`:485`) | Another number for the same counted thing, except a part of a group, a start value or a fair rounding | D-021, D-027, D-034 |
| Added rate | `added_rate` (`:866`) | "per week" | D-027 |
| Unknown denied | `denies_what_is_unknown` (`:902`) | "we shouldn't assume it was X" → "it wasn't X" | D-027 |
| "Alone" | `other_thing_alone` (`:935`) | "alone" moved to another subject | D-027 |
| Looks vs facts | `inferred_from_looks` (`:1003`), `mentions_picture` (`:1015`) | A job, relationship or feeling read from an image | D-028 |
| Several → many | `more_than_said` (`:581`) | "many", "most", "all" where the passage says "several", "some" | D-034 |
| Other people | `other_people` (`:549`), groups list (`:534`) | "parents" where the passages say "families" | D-034 |
| Added "of them" | `added_link` (`:569`) | "three of them" that no passage relates | D-034 |
| Feelings | `feelings` (`:1034`), `claims_a_feeling` (`:1039`) | "felt", "proud", "loved" … without a passage that has them | D-034 |
| Topic words | `names_topic`, `about_another`, `shares_topic` (`:197-227`) | Whether a sentence already names what a passage is about; skips needless model questions | D-031 |
| Only a figure differs | `only_figures` (`:374`) | The model names just a number as the difference | D-031 |

**Removed by D-038** after replay ablation on the development set: `lost_exception`, `drops_subject`, `added_time`, `unattributed_view`, `stronger_words` and the second-look trigger on the judge's own doubt (`_OWN_DOUBT`). None caught a problem statement there, and none had a test from a recorded real failure. The other fuzzy rules above were tested the same way; they also made no difference on that set, but stay because tests from recorded Gate B or live-run failures cover them. `only_figures` stays because switching it off lost a caught contradiction.

**Writing-side rules** that never change a status: `stock_phrase` (`:1171`), `copies` (`:343`), `repeats`, `says_again`, `adds_little`, `same_point` (`:256-297`), `asks_readers` and `to_readers` (`:246-251`), and `tells_the_story` (`:306`). They steer the agent and the writer (D-033, D-034).

**Length and shortening rules** (D-041, D-042), which never change a status:
- `requested_length` (`textcheck.py:1332`) and `requested_sentences` (`:1318`) read sentence, word and paragraph limits from the objective; unclear wording gives no limit.
- `times_of_day` (`:1370`), `same_time` (`:1391`) and `qualifiers` (`:1461`) decide whether a shortened draft kept every time, figure and qualifying word (`Toolbox._lost`, `agent/tools.py:611`).
- `name_hints` (`:1434`) builds the opt-in name prompt for recordings.

**Model-based follow-ups** (`followup.py`, D-031):
- `speaks`: is this passage a fact or an instruction to a writer?
- `topic`: what is this passage about?
- `connects`: will a reader connect the sentence with that topic?
- `disagrees`: does another passage give another answer for the same subject?

## 6. Agent loop

**Each iteration** (`run_agent`, `agent/runner.py:88-210`):
1. **Stop checks** (`:73-80`): cancelled; 20 steps; 600 s; 3 invalid actions in a row.
2. **Rebuild the context** (`_messages`, `:212`). The prompt is the system prompt `agent.md`, then the task (objective, brief and word limits, `_task` `:200`), then every step as a tool call and its result. The newest step and the current draft stay whole. When older results don't fit in 30,000 characters, they shrink to a note and their evidence IDs (`:230-235`).
3. **Ask the model** (`OllamaModel.chat`, `llm.py:100`), with thinking on and only the tools that can still do something (`Toolbox.definitions`, `agent/tools.py:326`). After a reply without a valid tool call, the next call is one corrective retry with a JSON schema of the tools and thinking off (`OllamaModel.choose`, `llm.py:132`; D-041); retries never follow each other.
4. **Act** (`_act`, `:154`). Only the first tool call counts. Arguments are validated by Pydantic. A repeated identical call returns `duplicate`, with what is still open. Errors become readable results with a status: `invalid`, `refused`, `limit`, `error` (`agent/records.py:32`).
5. **Record** the `Step` (`:109-134`): tool, arguments, result, evidence IDs, the model's stated reason, tokens and times. `on_step` saves it to SQLite at once (`service.py:56`).

**Tools** (`agent/tools.py:301-316`):

| Tool | Does | Limited by |
|---|---|---|
| `list_sources` | Titles, kinds, ownership | – |
| `search_evidence` | Keyword search, at most 5 hits (`evidence.py:45`) | 8 searches |
| `read_source` | Up to 20 passages in order | – |
| `write_draft` | The writer composes the post from chosen passages; a draft over the author's limit is shortened once | 4 drafts |
| `repair_draft` | The writer rewrites all flagged sentences, adds if too short | 3 repairs; a sentence whose repairs failed twice is skipped |
| `revise_sentence` | Replace or remove one sentence | 6 per run, 2 per sentence; the same two-failure cap |
| `finish` | `completed` or `insufficient_evidence` | refused once while work is open |
| `save_draft` | The agent writes sentences itself; registered only without a writer (tests and the pre-D-033 evaluation scripts) | 4 drafts |

**Where limits live.**
- Values: `Limits` (`config.py:42`).
- Loop limits: `run_agent`.
- Per-tool limits: each tool raises `LimitUsedUp`, for example `agent/tools.py:450`. The repair cap: `MAX_FAILED_REPAIRS` (`agent/tools.py:67`), `_require_repairable` (`:371`).
- Removing used-up tools from the model's view: `definitions` (`:302-342`).
- Model-call time: 90 s (`config.py:18`, used in `llm.py:223`). The writer gets at most 120 s (`agent/tools.py:63`).

**Stop reasons** (`agent/records.py:14`):
- `completed`, `completed_with_flags` and `incomplete` are set after the final check, by `outcome`.
- `insufficient_evidence` is the agent's own choice.
- `limit_reached` comes with `limit_hit`: steps, run time, invalid actions or model-call time.
- `cancelled`, and `failed` for an error.

## 7. Data model

SQLite, through SQLAlchemy (`db.py`). Schema version and small migrations are at `db.py:347-366`.

| Table | One line |
|---|---|
| `source` | One added source: title, kind, ownership, SHA-256, full text, details (`:72`) |
| `evidence` | One passage, with ID `S1-3`, kind, its place (page, paragraph, characters or seconds), section, heading, location header and the classifier's marks (`:89`) |
| `context_note` | A section note written by the model; never evidence (`:111`) |
| `evidence_fts` | Full-text index of passage text, filled by a trigger (`:128-130`) |
| `run` | One agent run: objective, limits, word limits, brief, model, stop reason, summary (`:149`) |
| `run_source` | Which sources a run may use (`:134`) |
| `step` | One agent step, with its full result (`:172`) |
| `sentence` | One sentence of a run's current draft (`:189`) |
| `sentence_evidence` | Which passages a sentence cites (`:141`) |
| `verification` | The check of a sentence's exact wording, cause included (`:209`) |
| `revision` | One change to a sentence, by the agent or the author (`:219`) |
| `author_decision` | A confirmation or rejection; rows are only added (`:235`) |
| `voice_sample` | The author's writing sample; never evidence (`:249`) |
| `voice_profile` | The one learnt voice profile (`:260`) |

```mermaid
erDiagram
    source ||--o{ evidence : "cut into"
    source ||--o{ context_note : "section notes"
    run }o--o{ source : "run_source"
    run ||--o{ step : records
    run ||--o{ sentence : drafts
    run ||--o{ revision : changes
    run ||--o{ author_decision : decisions
    sentence }o--o{ evidence : "sentence_evidence"
    sentence ||--o| verification : "checked as"
```

`author_decision` refers to a sentence by ID and exact text, without a foreign key. So a decision outlives an edit, but applies only while the text is unchanged (`db.py:261-273`). The voice tables stand alone.

## 8. Architecture decisions

| ID | Decision | Problem it addresses and why |
|---|---|---|
| D-011 | SQLite and one background thread | No extra services for one local user |
| D-012 | One status per whole sentence | Authors edit sentences; splitting costs model calls (tested as claim decomposition, D-037: kept off) |
| D-013 | Code always checks the final draft | Checks can't be skipped by the agent |
| D-014 | 127.0.0.1, no accounts | A local single-user tool |
| D-015 | LinkedIn first; formats live in one definition | One format keeps evaluation meaningful |
| D-016 | Hand-written agent loop | Context, ID checks, limits and trace are ours anyway; no framework needed |
| D-017 | Qwen3.5 4B on Ollama, thinking on for the agent | It passed every Gate A criterion first time |
| D-018 | The judge, with thinking off, compares; code checks quotes, numbers, ownership; `conflicting` added | No model label may decide alone |
| D-019 | Every save is checked; answers last a run; author saves the whole draft | The agent can't forget to check or shop for a second opinion |
| D-020 | Author decisions are separate records; only personal claims can be confirmed | What the sources say must not be overwritten |
| D-021 | The judge compares before one verdict; only "fully stated" passes | Its own reasons named missed problems |
| D-022 | A second look before a flag | Most false flags were harmless rewording |
| D-023 | Small React interface, Playwright tests with scripted replies | Two screens, many states |
| D-024 | A claim its source takes back isn't support | The model was inconsistent; code is steady |
| D-025 | Qwen reads images once; Whisper base hears recordings | Qwen read text best on the samples; notes never support alone |
| D-026 | Range ends, supposed claims and named "I" speakers rejected | The judge accepted them on the owner's files |
| D-027 | Rates, denied unknowns, misplaced "alone" rejected; start figures don't conflict | Accepted every time in first drafts; one false conflict |
| D-028 | Sentences about an image are compared with the image itself | Notes missed visible things |
| D-029 | Instruction passages never reach the judge; reported figures allowed | A hidden instruction was accepted |
| D-030 | Settings frozen for the Day 11 test | A fair, one-time final evaluation |
| D-031 | Short follow-up questions before acceptance | The decisive passage was present but ignored |
| D-032 | One model stays writer and checker in the MVP; release postponed (the checker part reversed by D-036) | A second model needs a download, memory and its own evaluation |
| D-033 | Writing is a separate model call | Drafts written inside the loop were short and copied |
| D-034 | Brief, voice profile, LinkedIn, X, Instagram | Posts read the same everywhere; the checker is unchanged |
| D-035 | Contextual chunks behind three flags, all off (PDF headers turned on by D-042) | No configuration met the rule on the development set |
| D-036 | MiniCheck-Flan-T5-Large as an independent verifier; `verifier_clears` is the default | Writer and judge share blind spots; the only mode that met the rule |
| D-037 | Claim decomposition, built and kept off | A two-fact sentence can pass on one fact; didn't meet the rule |
| D-038 | Six fuzzy wording rules removed | They caught nothing on the development set and had no recorded real case |
| D-039 | Clearing threshold stays 0.9; three warning levels | The calibrated threshold added false flags; authors need to know which flags matter most |
| D-040 | Injection classifier at ingestion, on; spotlighting off | The regex filter knew few wordings; spotlighting added false flags |
| D-041 | One corrective retry; at most two failed repairs per sentence; the author's length reaches the writer | Ollama's tool-call parser failed on some replies; drafts overshot "one or two sentences" |
| D-042 | Length parser, times of day, opt-in names for recordings, rechecks after edits, model setup script, PDF location headers on | Small gaps found before the final evaluation |

## 9. Known weaknesses

**Confirmed in the code**
- **One model writes and judges.** `main` passes the same `OllamaModel` to `ModelJudge` and `Writer` (`__main__.py:34-44`). Its blind spots are shared (D-032). MiniCheck (D-036) only clears answers in the default mode, so it doesn't catch what the judge misses, and it never sees images.
- **Keyword-only retrieval.**
  - Search is SQLite FTS5 with word stems (`db.py:154`, `db.py:731`).
  - `find_passages` takes at most 4 hits per source and 12 passages, plus neighbours (`verify.py:1149-1171`).
  - A paraphrase with no shared words is found only if the run has at most 24 other passages (`_unseen`, `verify.py:966`).
- **Conflicts can be missed.**
  - `_compare_sources` runs only on supported sentences without an image that alignment hasn't flagged (`verify.py:799`; D-048).
  - Within a source that supports the sentence, `rival_passages` looks only for another figure or time (`verify.py:1191-1202`). A disagreement in words alone is not searched for there.
  - It stops at the first disagreement (`verify.py:895`).
- **Lost context.**
  - `_check_context` sees only the last three sentences of the draft (`verify.py:924`).
  - It runs only for supported sentences.
  - It needs two "other" answers before it flags (`verify.py:938-949`).
- **Whole-sentence verdicts.** One verdict per sentence (D-012). A half-true sentence depends on the judge noticing the false half.
- **Fuzzy rules.**
  - Word lists such as the groups in `other_people` or the feelings in `feelings` miss synonyms and can flag true statements.
  - Instruction detection by regex knows only some wordings (`textcheck.py:768-779`); the classifier (D-040) and the model's `speaks` question back it up, and the classifier misses most orders addressed to a writer.
- **Time.**
  - A check that runs out of time is `unsupported` (`NOT_CHECKED`, `verify.py:1116`).
  - Runs can end at the 20-step limit by retrying revisions; seen live (TECH_STACK).
- **Measured rates.**
  - Wrongly flagged correct statements: 14 of 96 in Gate B set 3, and 7 of 28 in the final evaluation (README).
  - Drafts with a misleading sentence without a flag: 7 of 18 in the final evaluation.
  - Development set after Step 16 (labels from construction rules or an AI panel, checked by no person): 88 of 89 problem statements caught, 10 of 75 correct ones flagged.

**Hypotheses that need testing**
- The remaining misses are mostly a limit of the 4B model. A second checker model was tested (D-036): MiniCheck removed 3 false flags on the development set (p = 0.25) but caught no more problems, and alone it flagged 44% of correct statements.
- Splitting sentences into claims would help. Tested (D-037): the development set has few multi-fact sentences, and no flag changed.
- Hybrid retrieval (keywords plus meaning) would find passages the judge now misses. The remediation found retrieval was *not* the cause in its 10 cases (RESULTS-REMEDIATION), and Step 11 traced only 1 of 11 false flags to retrieval, so Step 13 wasn't triggered.
- Some fuzzy rules may cost more true statements than they catch. Measured per rule by replay on the development set (D-038): six were removed; 13 of the candidates never fired there, so the set can't show what the ten kept ones are worth.

## 10. Glossary

| Term | Meaning here |
|---|---|
| Agent | The model in a loop that picks its next tool call from the results so far |
| Tool | A Python method the agent may call, with arguments checked by Pydantic |
| Passage / evidence unit | One stored piece of a source, usually a sentence, with an ID like `S2-4` |
| Retrieved | Shown to the agent in this run; only retrieved passages may be cited |
| Ownership | *mine* or *someone_else*; decides who may say "I" |
| Judge | The model call that compares a sentence with passages (`ModelJudge`) |
| Verdict | The judge's single answer: `fully_stated`, `goes_beyond`, `contradicted`, `sources_disagree`, `not_mentioned` |
| Status | The final result per sentence, after code rules (section 4) |
| Warning level | Critical, Warning or Review for a flag, or a separate confirmation type; computed by `severity.py` (D-039) |
| Follow-up | A short, one-purpose model question asked before acceptance (D-031) |
| Deterministic | Same input, same output, decided by code |
| Fuzzy rule | A code rule that approximates meaning with word lists or patterns |
| FTS5 | SQLite's full-text search; ranks passages by shared words |
| Location header | Source title, page and section shown with a PDF passage; context, never evidence (D-035, D-042) |
| Brief | Platform, format, goal, readers, tone, hashtags and voice for one run |
| Voice profile | Traits of the author's writing, learnt from samples; never evidence |
| Trace | The stored steps of a run: tools, arguments, results, times |
| Context window | How much text the model sees at once; 16,384 tokens here (`config.py:16`) |
| Thinking | The model's hidden reasoning before answering; on for the agent, off for JSON answers and the corrective retry (`llm.py:157`, `llm.py:188`) |
| Corrective retry | One schema-constrained call after a reply without a valid tool call (D-041) |
| Injection classifier | `protectai/deberta-v3-base-prompt-injection-v2`, which marks instructions in sources when they are stored (D-040) |
| Gate A / Gate B | The agent benchmark and the checker test set from the roadmap |
| Independent verifier | MiniCheck-Flan-T5-Large, a second model that scores whether passages support a sentence (D-036) |
| Replay | Re-running an evaluation from recorded model calls, without the models (`evals/dev/replay.py`, D-038) |

## 11. Interview self-test

1. **What problem does Contigence solve?** AI writing tools invent facts and experiences. Contigence writes only from the author's sources and shows, per sentence, whether and where the sources say it.
2. **Why an agent and not one prompt?** The model decides what to read, what the post is about and how to repair flags, from tool results. Code limits it and checks its claims. A single prompt read everything at once and invented more (D-033).
3. **How do you stop the agent from citing evidence it never saw?** Only passages shown by a tool count as retrieved (`_show`). Tools refuse other IDs, and the checker flags them.
4. **How are limits enforced?** In code, outside the model: the loop checks steps, time and invalid actions; tools raise `LimitUsedUp`; used-up tools disappear from the model's tool list; a sentence whose repairs failed twice can't be repaired again.
5. **How does the context stay within 16K tokens?** It is rebuilt every step from the trace. Older results shrink to their evidence IDs, and the newest result and current draft stay whole.
6. **Walk through checking one sentence.** Find passages by keywords; the judge quotes and gives a verdict; the independent verifier may clear a "not mentioned" or "goes beyond"; code checks that quotes are real; follow-ups check for instructions, rival sources and lost context; `decide` applies rules for numbers, quotations, ownership, doubt and so on; `severity.py` gives the flag its level.
7. **Why can code only make results stricter?** A model can be persuaded; code rules are steady. If code could upgrade, a bug could hide a false claim.
8. **How are "I" claims protected?** A first-person sentence needs a passage from a *mine* source. Otherwise it is `needs_confirmation`, and only the author can confirm it, never a tool.
9. **What happens with prompt injection in a source?** When a source is stored, a classifier marks sentences that read as instructions to an AI; a regex and a model question catch orders to a writer. Marked sentences are removed from what the agent, writer and judge see, and an instruction is never support. It is detection, not a guarantee.
10. **How do you handle sources that disagree?** Code looks for passages with another figure or time for the same thing, and the model compares them one at a time. The sentence becomes `conflicting` and the agent is told to say that sources differ.
11. **Why is the writer a separate model call?** Inside the tool loop the model copied sentences and lost detail. With only the chosen material in context it writes better, and the checker still checks every sentence.
12. **How do images become evidence?** The model reads visible text and writes notes once, stored as different kinds. Notes never support alone; a sentence about what can be seen is compared with the original image.
13. **What are the main weaknesses?** The same small model writes and judges, and the second model only clears, retrieval is keyword-only, fuzzy rules cause false flags, and 7 of 18 final-evaluation drafts had a misleading sentence without a flag.
14. **How do you test without a GPU?** Tests replay recorded or scripted model replies. 1,453 backend tests (4 more are expected failures), 455 evaluation tests and 20 browser tests run offline; live runs are separate and reported with their sample sizes.
15. **What would you do next?** Steps 3 to 16 built the development and locked test sets, the evaluation and its baseline, tested contextual chunks, an independent verifier, claim decomposition, rule pruning, calibration and an injection classifier, and fixed agent reliability; Gate A passed after Steps 15b and 16. The one locked-set run (Phase 5, Step 17) failed 4 of 6 targets, and the post-evaluation fixes (D-043) haven't been re-measured on it. Still open: Step 9 (a custom verifier trained by distillation, deferred to the end), Gate B with the new code, and Day 12.

## 12. Where the documents disagreed with the code

**Found on 2026-12-20** while writing this map. All five are **fixed** in the documents.

- **D-011** named "NumPy for similarity". No similarity search exists: retrieval is SQLite FTS5 keywords only (`db.py:731`), as D-030 says, and NumPy is used only for audio (`media.py`). **Fixed** in D-011.
- **D-020** gave the LinkedIn default as 50 to 400 words. The app's default is 80 to 400 (`platforms.py:66`, D-034). **Fixed** in D-020. `config.LINKEDIN_POST` (`config.py:150`) still holds 50 to 400. The app doesn't use it, but the Day 10 and Day 11 evaluation scripts do (`evals/mvp/run.py`, `evals/mvp/remediation.py`); it is left for a later cleanup.
- **D-019** named `save_draft` and `revise_sentence` as the checked tools. The app always passes a writer (`__main__.py:37-44`), so the agent gets `write_draft`, `repair_draft` and `revise_sentence` (`agent/tools.py:301-316`). `save_draft` is registered only without a writer: in tests and in the evaluation scripts from before D-033 (`evals/mvp/run.py`, `evals/mvp/remediation.py`). **Fixed** in D-019.
- **The ARCHITECTURE platform table** left out the carousel's 80 to 320 words (`platforms.py:118`) and the X hashtag maximum of 2 (`platforms.py:85`, `:96`). **Fixed.**
- **The `added_time` rule** was credited to D-027 in ARCHITECTURE, step 7, but no decision records its origin. **Fixed:** it now says "origin not recorded". The rule itself was removed by D-038.

**Found on 2026-12-29**, checking every document against `6e745dd`. All **fixed** in the documents:
- This map's line references dated from Step 10; it lacked `injection.py`, `spotlight.py`, `severity.py`, `setup_models.py`, the `context_note` table, the warning levels, the corrective retry, the repair cap and the length rules.
- The DECISIONS index had no row for D-042, and its D-034, D-035 and D-041 statuses predated Steps 15b and 16.
- README and TECH_STACK said Gate A hadn't passed since 2026-12-13; it passed after Steps 15b and 16. README gave the development false flags as 11 of 75 and said contextual chunks stay off; after Step 16 they are 10 of 75 and PDF headers are on.
- The ARCHITECTURE repository tree listed neither the newer backend modules nor `evals/dev/`, `evals/human/` and `evals/benchmark/`.

**Found on 2026-12-30**, checking every document against `4c2ea9e`. All **fixed** in the documents:
- This map's line references dated from `6e745dd`; most had moved with D-043 and D-044. It lacked `niche.py`, `emoji.py` and `prompts/niche.md`, and its test counts and next steps predated Phase 5.
- progress.md listed an injection filter and calibration as later improvements, though Steps 11 and 12 built them, and said Gate A hadn't been rerun since the writing changes.
