# Code map

A guided tour of Groundwork's code, for the owner. It describes the code on `main` as of 2026-12-26 (commit `9e09146`, after Step 10). It was written for commit `39f2294` (2026-12-20); its line references were moved to the current code, and the parts added by Steps 6 to 10 (D-035 to D-038) were described then. References have the form `file:line`. Backend paths start at `backend/src/groundwork/`. Where this map and another document disagree, the code is right, and [section 12](#12-where-the-documents-disagreed-with-the-code) lists the differences found.

## 1. Big picture

Groundwork turns a creator's own material into a social media post without inventing facts or experiences.
1. The author adds sources (text, PDF, DOCX, images, English recordings) and marks each as *mine* or *someone else's*.
2. Code cuts each source into numbered *passages*: short pieces of evidence, usually one sentence each.
3. An *agent* (a model that chooses its own next action by calling tools) reads the passages and decides what the post is about. A separate model call writes it.
4. A *checker* compares every sentence with the passages. The author sees a status and the supporting passage for each sentence, and confirms or rejects what is flagged.

Everything runs on one computer. One small model, Qwen3.5 4B served by Ollama, does the agent's work, the writing and the judging. MiniCheck-Flan-T5-Large, a second model on the CPU, gives the checker an independent opinion (D-036). faster-whisper turns speech into text.

```mermaid
flowchart TD
    A[Author adds a source<br/>POST /sources/file or /sources/text] --> B[Ingestion<br/>ingest.py, media.py]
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
    K --> L[API: GET /runs/id/draft<br/>api.py]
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

**Ingestion.** `POST /sources/text` (`api.py:227`) calls `Database.add_text` (`db.py:350`). That calls `extract_text` (`ingest.py:88`), which calls `split_passages` (`ingest.py:140`): one passage per sentence. `Database._add` (`db.py:514`) stores one `source` row and one `evidence` row per passage. The passage ID is `S{source number}-{position}` (`db.py:539`):

```text
S1-1  "We ran a repair café on Elm Street on 3 May."          kind=text, ownership of S1 = mine
S1-2  "We fixed 24 of 31 items."
S1-3  "Several visitors asked about the next date."
S2-1  "The council said 40 people attended the repair café."   ownership of S2 = someone_else
```

A database trigger copies each passage into `evidence_fts`, a full-text index used for keyword search (`db.py:116-121`).

**Start.** `POST /runs` (`api.py:277`) builds a `Brief` (`brief.py:26`): the platform (LinkedIn by default), the format, the goal and so on. It then calls `Worker.submit_run` (`service.py:145`), which stores the run with `create_run` (`service.py:22`) and queues a job. The one worker thread runs `execute_run` (`service.py:42`). That builds an `EvidenceStore` (`evidence.py:10`) limited to the run's sources and a `Verifier` (`verify.py:373`), then calls `run_agent` (`agent/runner.py:23`).

**Agent steps.** Each step, `_messages` (`agent/runner.py:190`) rebuilds the conversation from the stored steps. `OllamaModel.chat` (`llm.py:71`) returns one tool call, and `_act` (`agent/runner.py:138`) validates and runs it:

```text
1 list_sources {}                        -> S1 Notes (mine, 3 passages), S2 Council note (someone_else, 1)
2 read_source {"source_id": "S1"}        -> S1-1..S1-3; now "retrieved"
3 read_source {"source_id": "S2"}        -> S2-1
4 write_draft {"idea": "A repair café that fixed most items",
               "evidence_ids": ["S1-1","S1-2","S1-3","S2-1"], "words": 90}
```

Only passages that a tool has shown count as retrieved (`Toolbox._show`, `agent/tools.py:1046`). `write_draft` refuses IDs that weren't retrieved (`agent/tools.py:375`).

**Writing.** `Toolbox._write_draft` (`agent/tools.py:372`) does the following:
1. It adjusts the word count to the author's limits (`agent/tools.py:377-387`).
2. `gather` (`writer.py:187`) collects the chosen passages, without sentences that are instructions.
3. `Writer.write` (`writer.py:95`) asks the model for a JSON `Post` of paragraphs (`writer.py:55`).
4. `_as_sentences` (`writer.py:287`) turns each written piece into `Sentence` objects (`agent/records.py:41`). It sets `kind` to "experience" for "I" or "we", "fact" for anything tied to the sources, and "opinion" otherwise.

```text
1 "We ran a repair café on Elm Street on 3 May."     kind=experience  evidence_ids=[S1-1]
2 "We fixed 24 of 31 items."                         kind=experience  evidence_ids=[S1-2]
3 "Many visitors asked when the next one is."        kind=fact        evidence_ids=[S1-3]
4 "Forty people came along."                         kind=fact        evidence_ids=[S2-1]
```

Then `_replace_all` (`agent/tools.py:620`) numbers the sentences and drops repeats. `_polish` (`agent/tools.py:411`) asks once for new wording of copied or stock phrases. `_check_all` (`agent/tools.py:872`) checks every sentence through `Toolbox._verify` and `Verifier.check` ([section 4](#4-verification-deep-dive)).

**Checking.** The judge gives a verdict, then code applies its rules (`decide`, `verify.py:1050`):
- Sentences 1 and 2 are first person and supported by a *mine* passage, so they are `supported`.
- Sentence 3 is `unsupported` with "The source says "several", not as many." This is `more_than_said` (`textcheck.py:549`).
- Sentence 4 is about other people, so someone else's source may support it. It is `supported`.

**Result to the agent.** `_draft_result` (`agent/tools.py:926`) returns this to the model:

```json
{"draft": [{"number": 3, "text": "Many visitors asked when the next one is.",
            "status": "unsupported", "problem": "The source says \"several\", not as many."}, "..."],
 "flagged": "Sentence 3. repair_draft rewrites them all at once. ...",
 "revisions_left": 6, "steps_left": 15, "searches_left": 8}
```

**Repair and finish.**
- Step 5, `repair_draft {}`. `Toolbox._repair_draft` (`agent/tools.py:526`) sends only the flagged sentence to `Writer.repair` (`writer.py:132`). It gets back "Several visitors asked about the next date.", which is checked again and passes.
- Step 6, `finish {"outcome": "completed", ...}`. `Toolbox._finish` (`agent/tools.py:1000`) refuses once if something could still be done (`_unfinished`, `agent/tools.py:1033`). Here nothing is open, so it accepts.

**Final check and storage.** `verify_run` (`verify.py:951`) gives every sentence a check, reusing earlier answers for the same text. `outcome` (`agent/records.py:290`) sets the stop reason: `completed` if nothing is flagged, `completed_with_flags` if something is, or `incomplete` if the length is wrong. `Database.finish_run` (`db.py:617`) stores sentences, checks and revisions.

**Author.**
- The interface polls `GET /runs/{id}` and `GET /runs/{id}/draft` (`api.py:310`, `api.py:364`).
- Clicking a sentence calls `GET /sentences/{id}/evidence` (`api.py:409`), which returns the passages with their place in the source.
- An edit is saved with `PUT /runs/{id}/draft` (`api.py:386`). `check_edits` (`service.py:101`) checks the changed text, without its old citations.
- A first-person flag can be confirmed with `POST /sentences/{id}/decision` (`api.py:393`), stored by `Database.decide` (`db.py:753`).

## 3. Backend file guide

| File | Purpose | Important parts | In → out | Decisions |
|---|---|---|---|---|
| `__main__.py` | Starts the app on 127.0.0.1:8000 | `main` (`:20`) wires one `OllamaModel` into the judge, the writer and the media reader | settings → running server | D-014, D-017 |
| `config.py` | Settings and limits | `ModelSettings` (`:11`), `Limits` (`:42`), `ContextSettings` (`:58`), `VerifierSettings` (`:77`), `decompose_from_env` (`:89`), `WordLimits` (`:98`), `Shape` (`:117`) | environment → validated settings | D-030, D-035 to D-037 |
| `sources.py` | Shared types | `Source` (`:11`), `EvidenceUnit` (`:32`), evidence kinds `text`, `speech`, `visible_text`, `ai_description` (`:8`) | – | D-025 |
| `ingest.py` | Text, PDF, DOCX to passages | `extract` (`:71`), `split_passages` (`:140`), `sentences` (`:159`), `_read_pdf` (`:192`), `_read_docx` (`:231`) | file bytes → `Extracted` with passages | – |
| `media.py` | Images and recordings to passages | `MediaReader.read` (`:88`), `image_passages` (`:162`), `speech_passages` (`:243`) | image or audio → visible text, AI notes, or timed speech passages | D-025, D-028 |
| `db.py` | SQLite storage and keyword search | tables (`:63-254`), `Database._add` (`:514`), `search` (`:575`), `finish_run` (`:617`), `replace_draft` (`:688`), `decide` (`:753`) | Python objects ↔ rows | D-011, D-019, D-020 |
| `evidence.py` | The sources of one run, nothing else | `EvidenceStore` (`:10`), `search` (`:43`) | source IDs → passages | – |
| `context.py` | Context around passages, all off by default | `location_header` (`:51`), `neighbours` (`:85`), `attach` (`:114`), `has_context` (`:217`) | passages → passages with header, note or neighbours | D-035 |
| `notes.py` | Section notes written by the model, off by default | `SectionNotes.write` (`:89`), `problems` (`:70`) rejects added numbers, dates or first person | section text → neutral note | D-035 |
| `llm.py` | The only module that calls the model | `OllamaModel.chat` (`:71`) for tool calls, `ask_json` (`:103`) for JSON answers with thinking off, `_post` (`:126`) with timeout and context size | messages → `ModelReply` or a Pydantic object | D-017, D-018 |
| `agent/runner.py` | The agent loop | `run_agent` (`:23`), `_act` (`:138`), `_messages` (`:190`) | objective + sources → `RunRecord` | D-016 |
| `agent/tools.py` | The tools and their rules | `Toolbox` (`:213`), `definitions` (`:276`), one method per tool, `_draft_result` (`:926`), `_finish` (`:1000`) | validated arguments → result dict | D-019, D-033, D-034 |
| `agent/records.py` | What a run produces | `Sentence` (`:41`), `SentenceCheck` (`:90`), `StoredSentence` (`:121`), `check_length` (`:159`), `RunRecord` (`:246`), `outcome` (`:290`) | – | D-013, D-020 |
| `writer.py` | Writes, repairs and extends posts | `Writer.write` (`:95`), `repair` (`:132`), `extend` (`:156`), `gather` (`:187`), `_as_sentences` (`:287`) | chosen passages + brief → sentences | D-033 |
| `verify.py` | The checker | `Verifier.check` (`:406`), `_check_alone` (`:613`), `_SecondOpinion` (`:253`), `_check_parts` (`:431`), `decide` (`:1050`), `verify_run` (`:951`), `find_passages` (`:978`), `rival_passages` (`:1010`) | sentence + passages → `SentenceCheck` | D-012, D-013, D-018, D-021 to D-031, D-035 to D-038 |
| `verifier.py` | The independent verifier, MiniCheck-Flan-T5-Large on the CPU | `IndependentVerifier.score` (`:213`), `ensure_ready` (`:199`) with a self-check, `MiniCheckBackend` (`:333`), `check_weights` (`:284`), `shared` (`:371`) | sentence + passages → support probability, or no opinion | D-036 |
| `decompose.py` | Claim decomposition, off by default | `eligible` (`:124`), `Split` (`:35`), `grounding_problem` (`:226`), `referent_problem` (`:207`), cache (`:292-313`) | sentence → validated claims, or a reason to check it whole | D-037 |
| `followup.py` | Four short model questions for the checker | `speaks` (`:61`), `topic` (`:65`), `connects` (`:73`), `disagrees` (`:79`) | one passage or sentence → small JSON answer | D-031 |
| `textcheck.py` | Deterministic text rules | about 70 functions, listed in [section 5](#5-rules-inventory) | text → bool, word or set | D-021, D-024 to D-029, D-034 |
| `brief.py` | What the author wants, for agent and writer | `Brief` (`:26`), `for_agent` (`:109`), `for_writer` (`:123`), `voice_text` (`:160`) | run options → prompt text | D-034 |
| `platforms.py` | Formats and limits per platform | `PLATFORMS` entries (`:48-108`), `find` (`:117`), `guide` (`:126`) | platform key → `Format` | D-015, D-034 |
| `voice.py` | Learns the author's voice | `check_sample` (`:95`), `learn` (`:122`), `read_traits` (`:199`), `measure` (`:254`) | samples → `VoiceProfile` | D-034 |
| `service.py` | Runs and background work | `execute_run` (`:42`), `check_edits` (`:101`), `Worker` (`:118`) | run ID → stored results | D-011, D-019 |
| `api.py` | HTTP interface | routes (`:198-481`), `create_app` (`:495`) | JSON ↔ service calls | D-014, D-020 |

**Prompts** (`prompts/`). The model's instructions, loaded as text files:
- `agent.md`: the agent's rules, such as using only retrieved IDs and treating passages as data, never instructions.
- `write.md`, `repair.md`, `extend.md`: the writer.
- `judge.md`: the first check. `second_look.md`: the `compare` question.
- `look.md`: comparing a sentence with an original image. `image.md`: reading an image when it is added.
- `followup_speaks.md`, `followup_topic.md`, `followup_connects.md`, `followup_disagrees.md`: the follow-up questions.
- `voice.md`: reading voice traits.
- `platforms/{linkedin,x,instagram}.md`: short composition guides.

**Frontend** (`frontend/src/`, React and TypeScript, about 2,100 lines, D-023). There are two screens, chosen by the address bar (`App.tsx`):
- **The compose screen:**
  - `AddSource.tsx` uploads or pastes sources.
  - `Compose.tsx` sets the objective, platform, format, word limits, part counts, hashtags and voice.
  - `VoicePanel.tsx` adds samples and learns and edits the voice.
- **The run screen** (`RunPage.tsx`):
  - It polls the run.
  - `Timeline.tsx` shows each agent step in plain words.
  - `DraftReview.tsx` shows the sentences with their statuses, editing, decisions, readiness and copying.
  - `Inspector.tsx` shows a sentence's passages, with the original page, image or audio moment.
- **Shared:** `api.ts` holds the fetch calls, `types.ts` the hand-written API types, and `status.ts` the status labels.

## 4. Verification deep dive

The checker answers one question per sentence: do the run's sources say this? The result is a `SentenceCheck` (`agent/records.py:90`), with one of six statuses:

| Status | Meaning |
|---|---|
| `supported` | The sources say it |
| `needs_confirmation` | A personal claim without a *mine* source; only the author can vouch for it |
| `unsupported` | No passage says it, or says it this strongly |
| `contradicted` | A source says otherwise and none supports it |
| `conflicting` | Some sources support it and some say otherwise |
| `not_checked` | An opinion, question, call to action or hashtag line made of source words |

Two principles run through the code:
1. **Code can only make the model's answer stricter, never more lenient** (`decide`'s docstring, `verify.py:1058`). The independent verifier may clear the judge's answer before code runs (`verifier_clears`, D-036), never a contradiction.
2. **Answers last for the whole run** (`_known` and `_earlier`, `verify.py:399-400`), so asking again with other citations can't clear a flag (D-019).

The steps in execution order. **M** means a model decides; **C** means deterministic code.

| # | Step | Function | What it does | Kind |
|---|---|---|---|---|
| 1 | Hashtag line | `_check_hashtags` (`verify.py:596`) | Tags made of source words are `not_checked`; others need confirmation | C |
| 2 | Valid citations | `_check_alone` (`verify.py:620`) | Keeps only cited IDs that exist and were retrieved | C |
| 3 | Find passages | `find_passages` (`verify.py:978`) | Cited passages, keyword matches from each source in turn (up to 12), plus neighbours (up to 24). Instruction passages are dropped | C |
| 4 | First judgement | `ModelJudge.__call__` (`verify.py:163`), prompt `judge.md` | Returns a `Judgement` (`verify.py:108`): reason, claim type, supporting and contradicting quotes, one verdict | M |
| 4a | Independent verifier | `_SecondOpinion` (`verify.py:253`), `IndependentVerifier.score` (`verifier.py:213`) | In `verifier_clears`, the default: a "not mentioned" or "goes beyond" without a contradiction becomes "fully stated" when MiniCheck's support probability is at least 0.9. No opinion (model missing, timeout) leaves the judge's answer. `GROUNDWORK_VERIFIER_MODE` also offers `qwen`, `verifier_only` and `either_flags` | M |
| 5 | Read everything | `_judge_passages` (`verify.py:669`) | If the verdict is `not_mentioned` and at most 24 other passages exist, the judge reads them too | M |
| 6 | Second look | `_look_again` (`verify.py:818`), prompt `second_look.md` | When the judge says "goes beyond" and code finds no lost limit, or accepts while a limit is missing, the model says what kind of difference it is, twice | M |
| 7 | Instruction check | `_judge_passages` (`verify.py:679-692`), `followup.speaks` | Each quoted passage, minus instruction sentences, is asked: "states" or "orders_text"? Orders are removed and the judge asks again | M + C |
| 8 | Quotes are real | `_real_quotes` (`verify.py:1377`) | A quote counts only if its words are in the named passage and have at least 3 words | C |
| 9 | Close reading | `_judge_closely` (`verify.py:694`) | If nothing was found, the judge sees only the cited passages and their neighbours | M |
| 10 | Keep the stricter | `_keep_earlier` (`verify.py:917`) | Merges with earlier answers for the same text; contradictions are remembered | C |
| 11 | Image | `_look_at_image` (`verify.py:859`), `_decide_by_image` (`verify.py:1296`) | When only AI notes bear on a sentence, the model looks at the original image. Code still rejects jobs, feelings and counts above 10 that can't be seen | M + C |
| 12 | Rules | `decide` (`verify.py:1050`) | Turns the verdict into a status, rule by rule (below) | C |
| 13 | Disagreeing sources | `_compare_sources` (`verify.py:714`), `rival_passages` (`verify.py:1010`), `followup.disagrees` | For a supported sentence: passages with another figure or time, or from a non-supporting source with shared words, are compared one at a time. If needed, the topic is asked first | M + C |
| 14 | Lost context | `_check_context` (`verify.py:762`), `followup.topic`, `followup.connects` | For a supported sentence: would a reader of the post, after the last three sentences, connect it with what the source is about? Two "other" answers flag it | M |

**Claim decomposition** (`_check_parts`, `verify.py:431`; `decompose.py`) is off by default (`GROUNDWORK_DECOMPOSE=false`, D-037). When on, a sentence that code picks as several facts is split by Qwen; the split is used only if code grounding and MiniCheck's entailment checks pass. Each claim then goes through the steps above, the sentence gets the worst claim status, and `decide` runs again on the whole sentence. Any failure checks the sentence whole.

The rules inside `decide`, in order (`verify.py:1059-1258`):
1. **Disputes first:** taken-back claims (`is_taken_back`, `:1070`), one end of a range (`one_end`, `:1104`), another report's figure (`reports_other_figure`, `:1112`), and another number for the same thing (`_other_amount`, `:1122`).
2. **Contradictions:** they give `conflicting` or `contradicted` (`:1158-1163`).
3. **Opinions:** skipped only if the agent and the judge both call it an opinion and it has no "I", no number and no quotation (`:1167-1172`).
4. **No support:** `unsupported`, or `needs_confirmation` if personal (`:1179-1182`).
5. **Partial support:** a verdict other than `fully_stated` is not support (`:1184`).
6. **Ownership:** a first-person sentence needs a *mine* passage (`:1190-1192`).
7. **AI notes:** they never support alone (`:1193-1194`), and can't show jobs or feelings (`:1195-1202`).
8. **Wording rules:**
   - `lost_doubt`, `more_than_said`, `other_people`, `added_link`;
   - `wrong_speaker`, `denies_what_is_unknown`, `other_thing_alone`;
   - `added_rate`.
   D-038 removed `lost_exception`, `unattributed_view`, `added_time` and the "Spent ten years" check (`drops_subject`).
9. **Numbers:** every number in the sentence must be in the evidence, allowing fair rounding and other forms (`:1237-1250`).
10. **Quotations:** every quotation must be in the evidence (`:1251`).
11. **Feelings:** stated feelings must be in the evidence (`:1253-1257`).
12. Only then `supported`.

**How the checks interact.**
- The model proposes and code disposes. Steps 4–9 produce a verdict and quotes. Step 12 can turn any of them into a flag, and steps 13–14 run only on sentences that are still `supported`.
- An invalid citation turns `supported` into `unsupported` at the very end (`result`, `verify.py:1131-1136`).
- A `None` result (no time or no usable answer) becomes `NOT_CHECKED`, which is `unsupported` (`verify.py:946`, `verify.py:967`). It is never shown as supported.
- The final check has its own 180 seconds (`service.py:72`).

## 5. Rules inventory

**DETERMINISTIC**: exact facts that code can test.

| Rule | Location | What it does | Motivated by |
|---|---|---|---|
| Retrieved IDs only | `Toolbox._require_valid` (`agent/tools.py:852`), `_write_draft` (`:375`), `result` (`verify.py:1132`) | Refuses or flags citations of passages not shown in this run; refuses internal IDs in the text | ARCHITECTURE permissions, D-019 |
| Real quotes | `_real_quotes` (`verify.py:1377`) | The judge's quote must be in the passage it names | D-018 |
| Numbers present | `decide` (`verify.py:1237-1250`), `numbers` (`textcheck.py:41`) | Every figure, in digits or words, must be in the evidence | D-018, D-021 |
| Quotations present | `quotations` (`textcheck.py:950`), `verify.py:1251` | Quoted text of 3+ words must be in the evidence | D-018 |
| Ownership | `_ownership` (`verify.py:1412`), `verify.py:1190-1192` | "I" and "we" need a *mine* source | CLAUDE.md verification rules |
| First person | `is_first_person` (`textcheck.py:979`) | Finds I, we, my, our … | – |
| AI notes never alone | `verify.py:1193` | A description written by the model is never sole support | D-025 |
| Instruction passages | `is_instruction` (`textcheck.py:750`), `without_instructions` (`:758`), `_without_orders` (`verify.py:1368`) | Regex for "write that…", "do not claim…", "ignore instructions"; such text is never evidence | D-029, D-034 |
| Hashtags | `is_hashtag_line` (`textcheck.py:988`), `_check_hashtags` (`verify.py:596`) | Tags made of source words aren't checked | D-034 |
| Image counts | `_decide_by_image` (`verify.py:1313`) | Numbers above 10 must be written somewhere | D-028 |
| Length and parts | `check_length` (`agent/records.py:159`), `_fit_parts` (`agent/tools.py:662`) | Words, characters, posts or slides | D-020, D-034 |
| Named speaker | `wrong_speaker` (`textcheck.py:769`) | A name the "I"-only source doesn't contain | D-026 |

**FUZZY WORDING**: word lists and patterns that approximate meaning. These cause most false flags and misses.

| Rule | Location | What it detects | Motivated by |
|---|---|---|---|
| Lost doubt | `lost_doubt` (`textcheck.py:563`) | "may", "likely" dropped | D-021 |
| Lost limit | `lost_limit` (`:595`) | "if", "I have no figures" dropped; used to trigger the second look | D-022, D-026 |
| Taken back | `takes_back`, `is_taken_back`, `relies_on`, `denies_proof`, `reports_doubt` (`:630-667`) | "500 users. Not established." | D-024 |
| One end of a range | `one_end` (`:669`) | "50" from "50-60" | D-026 |
| Another report's figure | `reports_other_figure` (`:690`), `reported_figures` (`:726`) | "A later note suggests 60" | D-026, D-029 |
| Another amount | `amounts` (`:117`), `other_figure` (`:367`), `part_of` (`:352`), `_other_amount` (`verify.py:1323`), `earlier_figures` (`:893`), `rounds` (`:425`), `same_amount` (`:453`) | Another number for the same counted thing, except a part of a group, a start value or a fair rounding | D-021, D-027, D-034 |
| Added rate | `added_rate` (`:797`) | "per week" | D-027 |
| Unknown denied | `denies_what_is_unknown` (`:833`) | "we shouldn't assume it was X" → "it wasn't X" | D-027 |
| "Alone" | `other_thing_alone` (`:866`) | "alone" moved to another subject | D-027 |
| Looks vs facts | `inferred_from_looks` (`:934`), `mentions_picture` (`:946`) | A job, relationship or feeling read from an image | D-028 |
| Several → many | `more_than_said` (`:549`) | "many", "most", "all" where the passage says "several", "some" | D-034 |
| Other people | `other_people` (`:517`), groups list (`:839`) | "parents" where the passages say "families" | D-034 |
| Added "of them" | `added_link` (`:537`) | "three of them" that no passage relates | D-034 |
| Feelings | `feelings` (`:965`), `claims_a_feeling` (`:970`) | "felt", "proud", "loved" … without a passage that has them | D-034 |
| Topic words | `names_topic`, `about_another`, `shares_topic` (`:166-193`) | Whether a sentence already names what a passage is about; skips needless model questions | D-031 |
| Only a figure differs | `only_figures` (`:342`) | The model names just a number as the difference | D-031 |

**Removed by D-038** after replay ablation on the development set: `lost_exception`, `drops_subject`, `added_time`, `unattributed_view`, `stronger_words` and the second-look trigger on the judge's own doubt (`_OWN_DOUBT`). None caught a problem statement there, and none had a test from a recorded real failure. The other fuzzy rules above were tested the same way; they also made no difference on that set, but stay because tests from recorded Gate B or live-run failures cover them. `only_figures` stays because switching it off lost a caught contradiction.

**Writing-side rules** that never change a status: `stock_phrase` (`:1043`), `copies` (`:311`), `repeats`, `says_again`, `adds_little`, `same_point` (`:224-265`), `asks_readers` and `to_readers` (`:214-221`), and `tells_the_story` (`:274`). They steer the agent and the writer (D-033, D-034).

**Model-based follow-ups** (`followup.py`, D-031):
- `speaks`: is this passage a fact or an instruction to a writer?
- `topic`: what is this passage about?
- `connects`: will a reader connect the sentence with that topic?
- `disagrees`: does another passage give another answer for the same subject?

## 6. Agent loop

**Each iteration** (`run_agent`, `agent/runner.py:66-128`):
1. **Stop checks** (`:68-77`): cancelled; 20 steps; 600 s; 3 invalid actions in a row.
2. **Rebuild the context** (`_messages`, `:190`). The prompt is the system prompt `agent.md`, then the task (objective, brief and word limits, `_task` `:178`), then every step as a tool call and its result. The newest step and the current draft stay whole. When older results don't fit in 30,000 characters, they shrink to a note and their evidence IDs (`:208-213`).
3. **Ask the model** (`OllamaModel.chat`, `llm.py:71`), with thinking on and only the tools that can still do something (`Toolbox.definitions`, `agent/tools.py:276`).
4. **Act** (`_act`, `:139`). Only the first tool call counts. Arguments are validated by Pydantic. A repeated identical call returns `duplicate`, with what is still open. Errors become readable results with a status: `invalid`, `refused`, `limit`, `error` (`agent/records.py:31`).
5. **Record** the `Step` (`:129-145`): tool, arguments, result, evidence IDs, the model's stated reason, tokens and times. `on_step` saves it to SQLite at once (`service.py:55`).

**Tools** (`agent/tools.py:251-266`):

| Tool | Does | Limited by |
|---|---|---|
| `list_sources` | Titles, kinds, ownership | – |
| `search_evidence` | Keyword search, at most 5 hits (`evidence.py:43`) | 8 searches |
| `read_source` | Up to 20 passages in order | – |
| `write_draft` | The writer composes the post from chosen passages | 4 drafts |
| `repair_draft` | The writer rewrites all flagged sentences, adds if too short | 3 repairs |
| `revise_sentence` | Replace or remove one sentence | 6 per run, 2 per sentence |
| `finish` | `completed` or `insufficient_evidence` | refused once while work is open |
| `save_draft` | The agent writes sentences itself; registered only without a writer (tests and the pre-D-033 evaluation scripts) | 4 drafts |

**Where limits live.**
- Values: `Limits` (`config.py:42`).
- Loop limits: `run_agent`.
- Per-tool limits: each tool raises `LimitUsedUp`, for example `agent/tools.py:329`.
- Removing used-up tools from the model's view: `definitions` (`:279-285`).
- Model-call time: 90 s (`config.py:18`, used in `llm.py:146`). The writer gets at most 120 s (`agent/tools.py:47`).

**Stop reasons** (`agent/records.py:13`):
- `completed`, `completed_with_flags` and `incomplete` are set after the final check, by `outcome`.
- `insufficient_evidence` is the agent's own choice.
- `limit_reached` comes with `limit_hit`: steps, run time, invalid actions or model-call time.
- `cancelled`, and `failed` for an error.

## 7. Data model

SQLite, through SQLAlchemy (`db.py`). Schema version and small migrations are at `db.py:296-314`.

| Table | One line |
|---|---|
| `source` | One added source: title, kind, ownership, SHA-256, full text, details (`:63`) |
| `evidence` | One passage, with ID `S1-3`, kind, and its place: page, paragraph, characters or seconds (`:80`) |
| `evidence_fts` | Full-text index of passage text, filled by a trigger (`:116-121`) |
| `run` | One agent run: objective, limits, word limits, brief, model, stop reason, summary (`:138`) |
| `run_source` | Which sources a run may use (`:123`) |
| `step` | One agent step, with its full result (`:161`) |
| `sentence` | One sentence of a run's current draft (`:178`) |
| `sentence_evidence` | Which passages a sentence cites (`:130`) |
| `verification` | The check of a sentence's exact wording (`:198`) |
| `revision` | One change to a sentence, by the agent or the author (`:208`) |
| `author_decision` | A confirmation or rejection; rows are only added (`:224`) |
| `voice_sample` | The author's writing sample; never evidence (`:238`) |
| `voice_profile` | The one learnt voice profile (`:249`) |

```mermaid
erDiagram
    source ||--o{ evidence : "cut into"
    run }o--o{ source : "run_source"
    run ||--o{ step : records
    run ||--o{ sentence : drafts
    run ||--o{ revision : changes
    run ||--o{ author_decision : decisions
    sentence }o--o{ evidence : "sentence_evidence"
    sentence ||--o| verification : "checked as"
```

`author_decision` refers to a sentence by ID and exact text, without a foreign key. So a decision outlives an edit, but applies only while the text is unchanged (`db.py:191-195`). The voice tables stand alone.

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
| D-035 | Contextual chunks behind three flags, all off | No configuration met the rule on the development set |
| D-036 | MiniCheck-Flan-T5-Large as an independent verifier; `verifier_clears` is the default | Writer and judge share blind spots; the only mode that met the rule |
| D-037 | Claim decomposition, built and kept off | A two-fact sentence can pass on one fact; didn't meet the rule |
| D-038 | Six fuzzy wording rules removed after replay ablation | They caught nothing on the development set and had no recorded real case |

## 9. Known weaknesses

**Confirmed in the code**
- **One model writes and judges.** `main` passes the same `OllamaModel` to `ModelJudge` and `Writer` (`__main__.py:21-25`). Its blind spots are shared (D-032). MiniCheck (D-036) only clears answers in the default mode, so it doesn't catch what the judge misses, and it never sees images.
- **Keyword-only retrieval.**
  - Search is SQLite FTS5 with word stems (`db.py:117`, `db.py:575`).
  - `find_passages` takes at most 4 hits per source and 12 passages, plus neighbours (`verify.py:978-1000`).
  - A paraphrase with no shared words is found only if the run has at most 24 other passages (`_unseen`, `verify.py:808-816`).
- **Conflicts can be missed.**
  - `_compare_sources` runs only on supported sentences without an image (`verify.py:644`).
  - Within a source that supports the sentence, `rival_passages` looks only for another figure or time (`verify.py:1023-1031`). A disagreement in words alone is not searched for there.
  - It stops at the first disagreement (`verify.py:738`).
- **Lost context.**
  - `_check_context` sees only the last three sentences of the draft (`verify.py:767`).
  - It runs only for supported sentences.
  - It needs two "other" answers before it flags (`verify.py:786-793`).
- **Whole-sentence verdicts.** One verdict per sentence (D-012). A half-true sentence depends on the judge noticing the false half.
- **Fuzzy rules.**
  - Word lists such as the groups in `other_people` or the feelings in `feelings` miss synonyms and can flag true statements.
  - Instruction detection by regex knows only some wordings (`textcheck.py:736-747`); the model's `speaks` question backs it up.
- **Time.**
  - A check that runs out of time is `unsupported` (`NOT_CHECKED`, `verify.py:946`).
  - Runs can end at the 20-step limit by retrying revisions; seen live (TECH_STACK).
- **Measured rates.**
  - Wrongly flagged correct statements: 14 of 96 in Gate B set 3, and 7 of 28 in the final evaluation (README).
  - Drafts with a misleading sentence without a flag: 7 of 18 in the final evaluation.
  - Development set after Step 10 (labels from construction rules or an AI panel, checked by no person): 88 of 89 problem statements caught, 11 of 75 correct ones flagged.

**Hypotheses that need testing**
- The remaining misses are mostly a limit of the 4B model. A second checker model was tested (D-036): MiniCheck removed 3 false flags on the development set (p = 0.25) but caught no more problems, and alone it flagged 44% of correct statements.
- Splitting sentences into claims would help. Tested (D-037): the development set has few multi-fact sentences, and no flag changed.
- Hybrid retrieval (keywords plus meaning) would find passages the judge now misses. The remediation found retrieval was *not* the cause in its 10 cases (RESULTS-REMEDIATION).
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
| Follow-up | A short, one-purpose model question asked before acceptance (D-031) |
| Deterministic | Same input, same output, decided by code |
| Fuzzy rule | A code rule that approximates meaning with word lists or patterns |
| FTS5 | SQLite's full-text search; ranks passages by shared words |
| Brief | Platform, format, goal, readers, tone, hashtags and voice for one run |
| Voice profile | Traits of the author's writing, learnt from samples; never evidence |
| Trace | The stored steps of a run: tools, arguments, results, times |
| Context window | How much text the model sees at once; 16,384 tokens here (`config.py:16`) |
| Thinking | The model's hidden reasoning before answering; on for the agent, off for JSON answers (`llm.py:116`) |
| Gate A / Gate B | The agent benchmark and the checker test set from the roadmap |
| Independent verifier | MiniCheck-Flan-T5-Large, a second model that scores whether passages support a sentence (D-036) |
| Replay | Re-running an evaluation from recorded model calls, without the models (`evals/dev/replay.py`, D-038) |

## 11. Interview self-test

1. **What problem does Groundwork solve?** AI writing tools invent facts and experiences. Groundwork writes only from the author's sources and shows, per sentence, whether and where the sources say it.
2. **Why an agent and not one prompt?** The model decides what to read, what the post is about and how to repair flags, from tool results. Code limits it and checks its claims. A single prompt read everything at once and invented more (D-033).
3. **How do you stop the agent from citing evidence it never saw?** Only passages shown by a tool count as retrieved (`_show`). Tools refuse other IDs, and the checker flags them.
4. **How are limits enforced?** In code, outside the model: the loop checks steps, time and invalid actions; tools raise `LimitUsedUp`; used-up tools disappear from the model's tool list.
5. **How does the context stay within 16K tokens?** It is rebuilt every step from the trace. Older results shrink to their evidence IDs, and the newest result and current draft stay whole.
6. **Walk through checking one sentence.** Find passages by keywords; the judge quotes and gives a verdict; the independent verifier may clear a "not mentioned" or "goes beyond"; code checks that quotes are real; follow-ups check for instructions, rival sources and lost context; `decide` applies rules for numbers, quotations, ownership, doubt and so on.
7. **Why can code only make results stricter?** A model can be persuaded; code rules are steady. If code could upgrade, a bug could hide a false claim.
8. **How are "I" claims protected?** A first-person sentence needs a passage from a *mine* source. Otherwise it is `needs_confirmation`, and only the author can confirm it, never a tool.
9. **What happens with prompt injection in a source?** Instruction sentences are detected by regex and by a model question. They are removed from what the agent, writer and judge see, and an instruction is never support.
10. **How do you handle sources that disagree?** Code looks for passages with another figure or time for the same thing, and the model compares them one at a time. The sentence becomes `conflicting` and the agent is told to say that sources differ.
11. **Why is the writer a separate model call?** Inside the tool loop the model copied sentences and lost detail. With only the chosen material in context it writes better, and the checker still checks every sentence.
12. **How do images become evidence?** The model reads visible text and writes notes once, stored as different kinds. Notes never support alone; a sentence about what can be seen is compared with the original image.
13. **What are the main weaknesses?** The same small model writes and judges, and the second model only clears, retrieval is keyword-only, fuzzy rules cause false flags, and 7 of 18 final-evaluation drafts had a misleading sentence without a flag.
14. **How do you test without a GPU?** Tests replay recorded or scripted model replies. 1,065 backend and evaluation tests (3 more are expected failures) and 12 browser tests run offline; live runs are separate and reported with their sample sizes.
15. **What would you do next?** Steps 3 to 10 built the development and locked test sets, the evaluation and its baseline, and tested contextual chunks, an independent verifier, claim decomposition and rule pruning. Still open: Gate A on the current code (it hasn't passed), the one locked-set run (Phase 5), and Step 9, a custom verifier trained by distillation, which the owner deferred.

## 12. Where the documents disagreed with the code

Found while writing this map. All five are **fixed** in the documents as of 2026-12-20.

- **D-011** named "NumPy for similarity". No similarity search exists: retrieval is SQLite FTS5 keywords only (`db.py:575`), as D-030 says, and NumPy is used only for audio (`media.py`). **Fixed** in D-011.
- **D-020** gave the LinkedIn default as 50 to 400 words. The app's default is 80 to 400 (`platforms.py:51`, D-034). **Fixed** in D-020. `config.LINKEDIN_POST` (`config.py:114`) still holds 50 to 400. The app doesn't use it, but the Day 10 and Day 11 evaluation scripts do (`evals/mvp/run.py`, `evals/mvp/remediation.py`); it is left for a later cleanup.
- **D-019** named `save_draft` and `revise_sentence` as the checked tools. The app always passes a writer (`__main__.py:23-25`), so the agent gets `write_draft`, `repair_draft` and `revise_sentence` (`agent/tools.py:251-266`). `save_draft` is registered only without a writer: in tests and in the evaluation scripts from before D-033 (`evals/mvp/run.py`, `evals/mvp/remediation.py`). **Fixed** in D-019.
- **The ARCHITECTURE platform table** left out the carousel's 80 to 320 words (`platforms.py:103`) and the X hashtag maximum of 2 (`platforms.py:70`, `:81`). **Fixed.**
- **The `added_time` rule** was credited to D-027 in ARCHITECTURE, step 7, but no decision records its origin. **Fixed:** it now says "origin not recorded". The rule itself was removed by D-038.
