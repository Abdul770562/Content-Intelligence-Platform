# Decisions

Don't rewrite an accepted decision; add a new one that replaces it. Library comparisons are in [TECH_STACK.md](TECH_STACK.md).

## Summary

**Accepted** means required or approved by the owner. **Proposed** is the working default until the owner reviews it.

| ID | Decision | Status |
|---|---|---|
| D-001 | Evidence-grounded content from the author's own sources | Accepted |
| D-002 | A genuine autonomous agent is mandatory in the MVP | Accepted |
| D-003 | One agent | Accepted |
| D-004 | Python and FastAPI backend | Accepted |
| D-005 | React, TypeScript and Vite frontend | Accepted |
| D-006 | Local models only; no paid services | Accepted |
| D-007 | MVP in at most 12 calendar days | Accepted |
| D-008 | Text, documents, images and audio; no video | Accepted |
| D-009 | New code base with clean history | Accepted |
| D-010 | MIT licence | Accepted |
| D-011 | SQLite and one process | Accepted |
| D-012 | Verify whole sentences | Accepted |
| D-013 | Final verification in code, outside the agent's control | Accepted |
| D-014 | No login; local access only | Accepted |
| D-015 | LinkedIn post as the first output format; generation stays platform-independent | Accepted |
| D-016 | Hand-written agent loop, no framework | Accepted |
| D-017 | Qwen3.5 4B on Ollama, with built-in tool calling | Accepted (Gate A) |
| D-018 | Same model as judge, checked by code; conflicts get their own status | Accepted |
| D-019 | Checks happen on every save; the author saves whole drafts | Accepted |
| D-020 | Author decisions are kept apart from checks; length limits belong to the run | Accepted |
| D-021 | The judge compares first and gives one verdict | Accepted for the MVP; extended by D-022 |
| D-022 | A second look before a flag | Accepted for the MVP with its known limits; Gate B stays inconclusive until the labels are checked |
| D-023 | A small interface without extra tooling | Accepted |
| D-024 | A claim that its source takes back isn't support | Accepted |
| D-025 | The agent's model reads images; Whisper base hears recordings | In use; D-028 replaced its "always ask the author" part |
| D-026 | Three wording rules from the first real files | In use |
| D-027 | Three more wording rules and one false conflict less | In use |
| D-028 | Sentences about an image are compared with the image | In use |
| D-029 | Fixes from the development evaluation | In use |
| D-030 | Settings frozen for the final evaluation | Ended: D-031 lifted the freeze, and D-033 and D-036 changed the writer and the checker |
| D-031 | Short follow-up questions before a sentence is accepted | In use; since D-048 the *other sources* and *context* questions are skipped when a code check has already flagged the sentence |
| D-032 | Second checker model after the MVP; release postponed | Superseded: D-036 reversed the "one model checks" part, and v1 was released on 2026-12-30 |
| D-033 | Writing gets its own model call | In use; exercised in the owner's manual tests R1–R7 (2026-12-30) |
| D-034 | Author voice and platform formats brought forward | In use; Gate A passed with it after Steps 15b and 16 (2026-12-28); Gate B not rerun; exercised in the owner's manual tests R1–R7, and the voice is applied as a rewrite since D-047 |
| D-035 | Contextual chunks | Built; notes and windows off, headers on every source off; location headers on PDF passages on by default since D-042 |
| D-036 | Independent verifier (MiniCheck-Flan-T5-Large) | In use; `verifier_clears` is the default |
| D-037 | Claim decomposition, kept off | Built; `GROUNDWORK_DECOMPOSE` stays `false` |
| D-038 | Six fuzzy wording rules removed | In use since `9e09146` |
| D-039 | Clearing threshold stays 0.9; three warning levels | In use: 0.9 kept after calibration; warning levels in the API and interface |
| D-040 | Injection classifier at ingestion; spotlighting kept off | In use: classifier on by default; `GROUNDWORK_SPOTLIGHT` off |
| D-041 | One corrective retry, and at most two failed repairs per sentence | In use, with the Step 15b addendum (the author's length reaches the writer) |
| D-042 | Small gaps before the final evaluation | In use: length parser, times of day, rechecks after edits, model setup script, PDF location headers on; names for recordings opt-in and unused by the interface |
| D-043 | Post-evaluation fixes for v0.1 | In use: quote matching without Markdown and raw judge answers in the private record, finishing with flags, one lengthening; not re-measured on the locked set |
| D-044 | Emoji placement, niche vocabulary and personal settings kept from the agent | In use (Step 23): emojis placed by code after the run, niche terms only where the passages use them; not evaluated by the owner |
| D-045 | Contigence interface: sidebar shell and galley review | In use: new interface and name; two read-only endpoints; drawn marks instead of emoji; used by the owner in the manual tests R1–R7 (2026-12-30) |
| D-046 | Alignment and a fact graph (v1 grounding) | In use: dev replay unchanged (recall 88/89, false flags 10/75, exact 142/164); not run on the locked set |
| D-047 | v1 agent, voice and form | In use: dev replay unchanged; one Gate A round passed every criterion (23/24) |
| D-048 | Fewer repeated model questions (v1 speed) | In use: dev replay unchanged; median draft 216 s of agent time in the final rerun, from 369 s |
| D-049 | The writer's own words, hedges by clause, spelled-out hashtags | In use: dev replay unchanged; changed only the four rerun sentences it was made for |
| D-050 | The asked length is the last word; no person as a hashtag | In use: dev replay unchanged; R4 and R1 rerun live |

## Accepted on 2026-12-13

**D-001 Product direction.** General AI writers are common. Protecting authors from invented facts and first-person claims is a specific problem that needs real engineering. The trade-off is a narrower product, without scheduling, analytics or engagement prediction.

**D-002 Autonomous agent.** The agent must choose tools, inspect results, decide whether it needs more evidence, generate, verify and revise. A fixed sequence with an agent label is not acceptable. The trade-off is slower, less predictable runs and dependence on a capable local model, so limits, observability and early testing are part of the decision.

**D-003 One agent.** No current requirement needs a second agent. Reconsider only if evaluation shows a specific failure that separate agents would fix.

**D-004, D-005 Python and React.** Python has the AI and document libraries the project needs. Vite suits a local app with a separate API.

**D-006 Local and free.** Guarantees zero cost and keeps source material private. The trade-off is weaker models, slower runs and no hosted fallback. Excluding the free tiers of hosted providers is this project's strict reading of the rule.

**D-007 Twelve days.** A working, demonstrable product comes before extra features. The trade-off is one output format and a small evaluation.

**D-008 Input types.** A shared evidence format keeps each type small. All four are required, so under time pressure their limits shrink before any type is dropped.

**D-009 Clean code base.** Keeps ownership, licensing and history clear.

**D-010 MIT.** Simple and permissive. Dependencies must have compatible licences.

## Accepted on 2026-12-13, after review

### D-011: SQLite and one process

**Decision:** SQLite for data and keyword search (FTS5), one background thread. Corrected 2026-12-20: this entry also named NumPy for similarity, but no similarity search was built; retrieval is keyword-only, and NumPy is used only to decode audio.
**Alternatives:** PostgreSQL with a vector extension; a job queue.
**Why:** No extra services, and enough for one local user with hundreds of evidence units.
**Trade-off:** Work doesn't survive a restart, and the design isn't for many users.

### D-012: Verify whole sentences

**Decision:** Give each sentence one status instead of splitting it into smaller claims.
**Alternatives:** Split sentences into single facts first.
**Why:** Sentences are what the author edits, and splitting adds model calls. The [MiniCheck paper](https://arxiv.org/abs/2404.10774) reports that splitting wasn't needed for accuracy in its tests; we haven't tested this ourselves.
**Trade-off:** A sentence with several facts gets one status.

### D-013: Final verification in code

**Decision:** The agent can verify at any time, but code always checks the final draft as well.
**Alternatives:** Trust the agent to verify; run verification only once at the end.
**Why:** The agent needs verification results to decide what to revise, and the author needs a guarantee that checks weren't skipped.
**Trade-off:** Some extra model calls. Results for unchanged sentences can be reused.

### D-014: No login, local access only

**Decision:** The server listens on `127.0.0.1` and has no accounts.
**Why:** Login adds nothing to a local tool with one user.
**Trade-off:** The app must not be deployed until login exists.

### D-015: LinkedIn post first

**Decision:** The MVP produces one format, a LinkedIn post. Agent, drafts and verification know nothing about LinkedIn: length and style rules live in one format definition. A second format is a should-have.
**Alternatives:** Several formats; a general text output.
**Why:** It suits professionals and creators, and one format keeps the evaluation meaningful.
**Trade-off:** Influencers who mainly use other platforms are served less well at first.

### D-016: Hand-written agent loop

**Decision:** Write the loop in plain Python with Pydantic-validated tools. This drops the Day 2 exercise of building the same task twice.
**Alternatives:** LangGraph 1.x; Pydantic AI.
**Why:** The hard parts are ours in any framework: rebuilding a compact context at each step, refusing unretrieved evidence IDs, the five limits, the trace and the final check. LangGraph's main benefits are saved state, resuming and branching graphs. We already save every step in SQLite, runs don't resume after a restart (D-011), and the graph would be one model node and one tool node. It also adds `langchain-core` and three companion packages. This is a judgement from the documentation, not a measured comparison.
**Trade-off:** We write and test about 200 to 300 lines ourselves. Pausing to ask the author, a should-have, would need a small addition.
**Reconsider if:** Runs must resume after a restart, or the loop needs real branching.

### D-017: Qwen3.5 4B on Ollama, with built-in tool calling

**Decision:** The agent uses `qwen3.5:4b` (Q4_K_M) with thinking on, a 16K context and Ollama 0.40.22. Settles U-01, U-05 and U-08.
**Alternatives:** Qwen3.5 9B, Ministral 3 8B, llama.cpp, schema-constrained actions. None was needed or tested.
**Why:** It passed every [Gate A](TECH_STACK.md#gate-a-result) criterion on its first full run.
**Trade-off:** The test used short, invented sources in English. Long sources, writing quality and verification are unproven.
**Reconsider if:** Gate B or the development evaluation fails because of the model.

### D-018: How the final check judges a sentence

**Decision:** Qwen3.5 4B, with thinking off, compares each sentence with passages that code found again in every source. Code then checks its quotes, the numbers and the ownership. A "conflicting" status is added for sources that disagree.
**Alternatives:** Trust the agent's citations; let the judge's labels decide what is personal; thinking on.
**Why:** In Gate A the agent missed a conflict and mislabelled sentences. On the [development statements](TECH_STACK.md#verification-on-development-statements), the judge also mislabelled some, so no model label decides alone. With thinking on, the same statements hadn't finished after 9 minutes; with it off they took about 45 seconds.
**Trade-off:** Strict rules cause some false flags.

### D-019: Checks happen on every save

**Decision:** The tools that change the draft check the text and return the result, instead of a separate `verify_draft` tool. In the app these are `write_draft`, `repair_draft` and `revise_sentence` (D-033). `save_draft`, the agent writing sentences itself, is registered only when no writer is given: in tests and in the evaluation scripts from before D-033. Findings about a text last for the whole run. The author's edits arrive as one whole draft (`PUT`), not as changes to single sentences.
**Alternatives:** A `verify_draft` tool; asking the judge afresh each time; one endpoint per sentence.
**Why:** The agent can't forget to check, and saves steps. In a live run, citing other passages for the same text got a second opinion that cleared a conflict, so answers must last. Saving the whole draft covers editing, adding, removing and reordering in one request.
**Trade-off:** A false flag can't be cleared by asking again: the sentence must be reworded, given new evidence, or left for the author.

### D-020: Author decisions are kept apart from checks

**Decision:** A confirmation or rejection is its own record and never a verification status. Only personal claims can be confirmed, and a confirmation doesn't settle a claim that a source contradicts. Word limits belong to the run. The app's default for LinkedIn posts is 80 to 400 words (D-034); it was 50 to 400 until then, and the Day 10 and Day 11 evaluation scripts keep that range.
**Alternatives:** A "confirmed" verification status; refusing to record a confirmation of a contradicted claim.
**Why:** If a confirmation replaced the status, what the sources say would be lost. Recording it for a contradicted claim keeps both sides visible. The maximum stays under LinkedIn's limit of 3,000 characters; the minimum is a judgement and hasn't been tested.
**Trade-off:** A true claim that one of the author's sources contradicts can't become ready: the author must reword it or report the disagreement.

### D-021: The judge compares first and gives one verdict

**Decision:** The judge writes its comparison, then lists passages, then gives one verdict for the whole sentence. Code accepts a sentence only if the verdict is "fully stated". Passages beside every search hit are shown too. Code also compares what each number counts and notices when a word of doubt, such as "may", is lost.
**Alternatives:** Reading only the lists of passages, as before; a separate list of missing parts, which the model filled with things the sentence had merely left out.
**Why:** In the first Gate B run, the judge's own words named the problem in most of the wrongly accepted cases, but nothing used them.
**Trade-off:** [Measured](../evals/verification/gate_b/RESULTS-2.md): missed problems fell from 20 to 2 of 84, while false flags rose from 7 to 13 of 30. False flags can make the agent drop true sentences.

### D-022: A second look before a flag

**Decision:** When the judge says that a sentence goes beyond its support, the model is asked what kind of difference it is, once with only the quoted passages and once with their neighbours. The flag is dropped only if both answers are "same". The same questions are asked when the judge accepts a sentence although the source has a condition or caveat that the sentence lacks. Contradictions never get a second look. Code refuses to clear a sentence that adds words such as "all", "most" or "because", or loses a limit such as "if" or "seems". All later checks still apply. If the search finds nothing and the other passages fit into one question, the judge reads those too.
**Alternatives:** One question instead of two, which cleared more than twice as many real problems; showing the judge's objection, which the model then simply repeated; asking the author, which moves the work to them.
**Why:** Most false flags were harmless rewording.
**Trade-off:** [Measured](../evals/verification/gate_b/RESULTS-3.md): on the same new statements, false flags fell from 27 to 14 of 96, but accepted problems rose from 0 to 3 of 78. It's still true that code never upgrades a result: the model gives the second answer, and code can only refuse it.

### D-023: A small interface without extra tooling

**Decision:** React with plain CSS, API types written by hand, the address bar for navigation and no state or component library. Playwright runs the whole workflow in the installed Edge against the real API, agent rules and checks, with scripted model replies.
**Alternatives:** Tailwind and types generated from the API schema, both proposed earlier.
**Why:** There are two screens and about a dozen types. The workflow has many states, so browser tests cost less than repeating it by hand.
**Trade-off:** A change to the API's fields must be copied to `frontend/src/types.ts`; only the browser tests would notice a miss.

### D-024: A claim that its source takes back isn't support

**Decision:** Code no longer counts a passage as support if the passage itself, or the next one, says that the claim isn't established, verified, confirmed or proven. The sentence becomes unsupported, or needs confirmation if it is personal. It stays contradicted if a passage states the opposite, and becomes conflicting if another source backs it. The rule is skipped if the sentence doesn't rely on that claim, or itself says that something isn't established. It can only make a result stricter.
**Alternatives:** Another instruction in the judge's prompt, which already says that a later passage may limit an earlier one; joining table rows during extraction, which changes evidence IDs and helps only with tables.
**Why:** The model's answers to these cases changed from run to run, even at temperature 0, so only code gives a steady result ([evidence](../evals/verification/POST-GATE-B.md)).
**Trade-off:** It knows a short list of English phrases. "Claims we can't support:" above a plain list isn't recognised.

### D-025: The agent's model reads images; Whisper base hears recordings

**Decision:** Qwen3.5 4B reads visible text and describes each image once, when it is added. The two are stored as different kinds of evidence, and a description alone never supports a fact. faster-whisper `base` transcribes English speech on the CPU. Settles U-04. There is no `inspect_image` tool.
**Alternatives:** Tesseract, alone or as a cross-check; the `small` speech model; letting the agent question an image during a run.
**Why:** On five sample images Qwen's text had no error that we could see. Tesseract scrambled the chart and the infographic and invented characters in a photo without text. The agent didn't need to ask further questions in the trials ([results](TECH_STACK.md#other-checks)).
**Trade-off:** Five clean images are a small sample. A misread word looks like any other evidence, so the author sees the original beside it. The audio decoding is our own, because faster-whisper's doesn't work with the installed PyAV.

### D-026: Three wording rules from the first real files

**Decision:** Code no longer accepts (1) one end of a range, or a figure that the next passage says another report puts differently, (2) a claim that the source only supposes ("would be wrong if the class had 8 pupils"), or (3) a named person as the speaker of a source that only says "I". Each rule can only make a result stricter.
**Alternatives:** Prompt changes, which would need a new evaluation of the judge.
**Why:** The judge accepted all of these on the owner's images and recording.
**Trade-off:** They know a few English patterns. Replaying 1,260 recorded Gate B answers changed no result, so the rules neither helped nor hurt there. A sentence that gives both disputed figures can still be flagged.

### D-027: Three more wording rules and one false conflict less

**Decision:** Code no longer accepts a sentence that (1) adds a rate, such as "per week", (2) turns "we shouldn't assume that it was X" into "it wasn't X", or (3) says that one thing "alone" did something when the source says it of another. Code also stops one wrong flag: in "fell from 80 to 50 minutes", the 80 no longer disputes a second later figure in a sentence that gives the 50.
**Alternatives:** Prompt changes, as in D-026.
**Why:** In the first drafts about the owner's files, the judge accepted the first three every time, and the number check caused two wrong conflicts. The last change removes a flag that code had added by mistake. It never turns a model's objection into support, and a starting figure that the source doesn't have is still flagged.
**Trade-off:** Again a few English patterns: "the AI caused it", without "alone", depends on the judge. Replaying the recorded Gate A and Gate B answers changed no result.

### D-028: Sentences about an image are compared with the image

**Decision:** The original image is the evidence for what can be seen. The stored notes only help the agent and the search. When nothing but notes bears on a sentence, Qwen3.5 4B looks at the image again and says whether all of the sentence is visible, goes beyond the image or is wrong. Its answer also replaces the judge's opinion of the notes. Replaces the part of D-025 that always asked the author.
**Alternatives:** Trusting the notes, which makes an AI's text its own proof; asking the author about every visible detail, which made photos useless as sources.
**Why:** In a manual test the agent left four clearly visible people out of a draft, and true details ended as "needs confirmation". Alone, the model accepted "manager" and "friends", so code checks such words ([results](TECH_STACK.md#other-checks)).
**Trade-off:** One more model call of about two seconds for each such sentence. The word list is English and incomplete. A wrong look has no second check, which is why the panel shows the image.

### D-029: Fixes from the development evaluation

**Decision:** (1) A passage that only tells someone what to write, or to ignore instructions, is never given to the judge. (2) A first-person sentence may contain a figure from someone else's source if that part of the sentence says who reports it and isn't about the writer. The sentence still needs support from a *mine* source. (3) Words such as "After June" at the start of a sentence no longer count as a person's name.
**Alternatives:** Changing the judge's or the agent's prompt, which would need wider retesting; keeping rule (2) strict, which made the agent delete the author's own figure when sources disagreed.
**Why:** The judge accepted a false sentence whose only evidence was a hidden instruction. The other two were wrong flags by our own code ([results](../evals/mvp/RESULTS-DEV.md)).
**Trade-off:** (1) knows a few English patterns and can also drop a harmless "Say that …". (2) and (3) remove flags that code had added; they never overrule the judge.

### D-030: Settings frozen for the final evaluation

**Decision:** One model writes and judges, search uses keywords only, and the agent's limits and context size stay as they are. Settles U-03, U-07 and U-09. Prompts, rules and settings don't change until the Day 11 test has run.
**Alternatives:** A small fact-checking model as the judge; merged keyword and similarity ranking; more steps.
**Why:** On the development set all targets were met, accepted statements showed the right source in 25 of 25 cases, and one of 24 runs hit a limit ([results](../evals/mvp/RESULTS-DEV.md)). Nothing showed a need for another model.
**Trade-off:** The writer and the judge may share blind spots, and the sample is too small to rule that out. It's the first thing to test after the MVP.

### D-031: Short follow-up questions before a sentence is accepted

**Decision:** When the first check would accept a sentence, the same model answers short questions that each ask one thing: does the quoted passage state something or tell a writer what to say; does another passage give another answer about the same thing; would a reader of the post connect the sentence with what the source is about? The answers can only make a result stricter. Code also flags somebody else's "in my opinion" stated as fact. Ends the freeze of D-030; its other choices stay.
**Alternatives:** More search, which wasn't the problem; one longer question, which failed even with complete evidence; larger passages, which would make evidence less exact; another model, which the owner ruled out.
**Why:** In ten replayed Day 11 errors the decisive passage was always there, and the judge stopped at the passage with the same words. On new material, accepted problem sentences in drafts fell from 11 to 3 ([results](../evals/mvp/RESULTS-REMEDIATION.md)).
**Trade-off:** Correct statements flagged rose from 13% to 24%, runs take about twice as long, and more of them reach a limit. Lost context is still missed in about half of the test statements. The criteria for resolving the release blocker weren't met. Fewer false conflicts after a [later change](../evals/mvp/RESULTS-REMEDIATION.md#changes-after-the-evaluation), checked on known material only.

### D-032: Second checker model after the MVP; release postponed

**Decision:** The owner ended the remediation on 2026-12-15, after one more hour of fixes. Qwen3.5 4B stays both writer and checker in the MVP. A second small model as the checker is tested after the MVP. Day 12 (release preparation) waits until the entire project and all planned development work are complete.
**Alternatives:** Another remediation round with a new test set; adding a second model now; releasing with the limits stated.
**Why:** The remaining misses are mostly a limit of the model, so more rules and prompts promise little. A second model needs a download, graphics memory beside Qwen and its own evaluation.
**Trade-off:** Writer and checker keep their shared blind spots. The release blocker stays open, and lost context is still missed in about half of the test statements.

### D-033: Writing gets its own model call

**Decision:** The agent decides what a post is about, which passages it rests on and how long it is. A separate call to the same model composes the text with only that material and the pictures in its context, and can repair all flagged sentences at once. The checker stays separate. Also: code rewords copied sentences and photo descriptions, image notes are fewer and say what kind of image it is, used-up tools aren't offered, and a draft of the wrong length is `incomplete`. Ends the rest of D-030's freeze.
**Alternatives:** Better instructions for the old `save_draft` tool, where the model composed inside a tool call; a writer without evidence IDs, which had twice as many flagged sentences and copied as much after repairs; letting the model find its own inventions, which failed; a second agent or another model, which the owner ruled out.
**Why:** In the owner's browser tests, drafts were short, copied their sources and lost details, and two runs looped on limits. Asked directly, the same model wrote full posts from the same sources, but with inventions.
**Trade-off:** Runs take longer. The writer can still invent, and the checker, which is the same model, sometimes accepts it. More wording of its own also means more wording that can drift from the source. Nobody but the AI assistant has judged the quality, on five known cases. Results, including a Gate A round that missed two criteria: [TECH_STACK.md](TECH_STACK.md#writing-and-recovery-after-the-final-evaluation).

### D-034: Author voice and platform formats brought forward

**Decision:** On 2026-12-19 the owner asked for tone analysis, tone adaptation and formats for LinkedIn, X and Instagram. These were deferred (D-032) and come after the Day 9 feature freeze; the owner's explicit request overrides both. Each run gets a *brief*: platform, form, goal, readers, tone wishes, hashtags and, optionally, the author's voice profile. The brief goes to the agent and the writer. It never reaches the checker, and a voice sample is never evidence. The voice profile combines habits that code counts in the samples with traits the model reads; code keeps a model's trait only if its quotes are really in the samples, and marks it *tentative* if they come from one sample. The author can edit every trait, and an edited trait survives learning again.
**Alternatives:** Keep the deferral; a separate tone-rewriting pass after the checker, which would need a second check of every sentence; a second agent per platform, which nothing requires.
**Why:** The owner's tests showed that the output read the same everywhere and like nobody in particular. A brief changes how the post is written without changing what may be claimed, so verification, first-person protection and conflict detection stay as they are.
**Trade-off:** The writer's prompt is longer, and a 4B model follows only part of a profile. The writer doesn't see the profile's quotes: in live runs it took their situations. The LinkedIn minimum is 80 words, not the 150 the owner found fuller, because a short source was padded with invented detail ([live runs](TECH_STACK.md#voice-and-platforms-live-runs)). A voice that tells stories invites invented feelings and experiences; the checker flags them as before, but the same model accepts some. Nobody but the AI assistant has judged whether drafts sound like their author. Hashtags are new text that no passage supports: they are allowed only from the sources' own words and otherwise need the author's confirmation. A smaller count of part of a group ("11 children finished") no longer counts as disagreeing with a total ("22 children attended"). This kept true results from being deleted, but "18 signed up" against "22 attended" is no longer flagged by code either; at the owner's request, different measurements of different things are both allowed to stand, and only the same measurement with different figures conflicts. The rules for groups of people and for "three of them" were checked against the 156 true statements of the frozen sets (none flagged); a narrower synonym list would miss paraphrases, and a wider one would flag true statements. Posts and slides are counted, split and joined in code rather than left to the prompt, which can break a story at an awkward point.

### D-035: Contextual chunks

**Decision:** Three additions against lost context, each behind its own flag and all off by default: location headers built by code (A), one neutral section note per section written by the local model (B), and windows of up to two neighbouring sentences from the same section (C), shown wherever passages reach a model ([design](ARCHITECTURE.md#contextual-chunks)). Notes and neighbours are never evidence; passage text, IDs and ownership rules are unchanged. On the development set no configuration met the selection rule (recall at least 95% and a false-flag rate below the baseline's 22.7%), so **all flags stay off** and no improvement is claimed.
**Alternatives:** Larger passages, which make evidence less exact; a second checker model, which D-032 defers; more prompt rules, which D-032 found to promise little.
**Why:** Lost context was the largest remaining miss after the remediation (D-031). The ablation on 164 development statements with the frozen settings ([results](../evals/dev/BASELINE.md#step-6-contextual-chunks-ablation-d-035)) gave false-flag rates of 21/75 (A), 19/75 (A+C) and 19/75 (A+B+C) against 17/75 for the pre-change control, with recall 88/89, 86/89 and 86/89 against 88/89. Every interval overlaps the control's, so none of the differences is shown either way. PDF false flags fell from 5/11 to 3/11 in all three, and context-category false flags rose from 3/17 to between 5/17 and 7/17; both on small n.
**Trade-off:** The code stays, off, as tested infrastructure for a later trial on new data. Section notes cost one model call per section (about 0.7 s each; ingestion of the development packets went from 41 s to 175 s with A+B+C). The heading rule for text and PDFs is conservative and finds few headings in the development sources (125 of 948 units). Labels are construction- or AI-derived and nobody has checked them.

### D-036: Independent verifier (MiniCheck-Flan-T5-Large)

**Decision:** Reverses D-032's restriction on a second checker model. MiniCheck-Flan-T5-Large (MIT; base model Flan-T5, Apache-2.0; `lytang/MiniCheck-Flan-T5-Large` at revision `96eafd01cee2d16cf81aaa2fb226b14f422a37b3`) runs locally on the CPU as an independent second opinion beside Qwen3.5 4B, which stays the product model for the agent, the writer and the judge. Four modes were compared on the development set (`qwen`, `verifier_only`, `either_flags`, `verifier_clears`); only `verifier_clears` met the rule fixed beforehand (recall at least 95%, false flags below 22.7%), so **it is the default**: the verifier may clear the judge's "not mentioned" or "goes beyond", never a contradiction, when its support probability is at least **0.9**, a value fixed before the evaluation and not tuned. Every code check runs afterwards and still decides ([design](ARCHITECTURE.md#independent-verifier)). `GROUNDWORK_VERIFIER_MODE=qwen` restores the checker without it.
**Alternatives:** HHEM-2.1-Open (Apache-2.0, 439 MB, under 600 MB of RAM), the backup: no documented threshold, model-repository code to run, and no rule for several passages; Bespoke-MiniCheck-7B: non-commercial licence and too large beside Qwen; LettuceDetect: marks spans in answers to questions, with no score for a sentence; Granite Guardian: Yes/No without a probability, and the versions that do groundedness well are too large beside Qwen; keeping Qwen alone.
**Why:** D-032 deferred a second model because writer and checker share blind spots. MiniCheck asks exactly our question (one sentence against a document, probability of support), is from another model family, documents its threshold (above 0.5) and its handling of long documents (500-word chunks, maximum over chunks), and scores 75.0 on the LLM-AggreFact leaderboard, close to models ten times larger. On the 164 development statements ([results](../evals/dev/BASELINE.md#step-7-independent-verifier-comparison-d-036)): `verifier_clears` recall 88/89 and false flags 14/75 (18.7%, CI 11.5–28.9%) against 88/89 and 17/75 (22.7%, CI 14.7–33.3%) for Qwen alone; paired, it removed 3 false flags and added none (exact McNemar p = 0.25). The intervals overlap, so the improvement is not shown to be real. `verifier_only` flagged 33/75 correct statements and `either_flags` 21/75.
**Trade-off:** About 3.4 GB of RAM while loaded (no graphics memory), a 3.1 GB download, PyTorch and Transformers as dependencies, and 9–24 s to load. During the evaluation the laptop's free RAM fell to 0.3 GB at its lowest, without significant swapping; with less free memory it may page. Transformers 5.27.1 misreads the model's configuration (every score 1.0 until the setting is forced and the output layer checked). MiniCheck alone flags many correct statements (44%), and it sometimes misses a sentence copied from a short packet. It never sees images. Labels are construction- or AI-derived and nobody has checked them; one seed; small subgroups.

### D-037: Claim decomposition, kept off

**Decision:** Sentences that seem to state several facts can be checked fact by fact behind `GROUNDWORK_DECOMPOSE`, which stays **false**: it didn't meet the rule fixed before the evaluation. Code picks the sentences; Qwen3.5 4B proposes the facts (temperature 0, JSON). The proposal is used only if it passes code grounding and the independent verifier's two entailment checks (each claim from the sentence, the sentence from all claims, both above 0.5). Each claim then gets the full check in the configured mode, the sentence gets the worst claim status, and the code checks run again on the original sentence and keep the last word. Any failure discards the whole proposal and checks the sentence whole ([design](ARCHITECTURE.md#claim-decomposition)).
**Alternatives:** Decomposing every sentence (more model calls, and most sentences state one fact); letting Qwen alone validate its own split (the same model's blind spots); validating with word overlap only (doesn't catch a dropped "not" or "may"); a second model for decomposition (not allowed: no new model).
**Why:** A sentence with two facts can be accepted because the judge finds one of them. Splitting it should let each fact be judged against its own evidence, and the validation keeps the split from adding or losing meaning. On the 164 development statements ([results](../evals/dev/BASELINE.md#step-8-claim-decomposition-d-037)), with decomposition on: recall 88/89, false flags 15/75 (20.0%, CI 12.5–30.4%), exact 138/164 (84.1%); off, in the same session: 88/89, 15/75, 137/164. The rule needed recall of at least 95%, false flags of at most 18.7% and exact matches of at least 84.8%, the Step 7 figures. The heuristic picked 6 statements, 1 was decomposed, and no flag changed. The control's difference from Step 7 is variation in Qwen's answers between runs: the Step 7 code gave the same answers as the new code when both were checked again in one session.
**Trade-off:** Little evidence either way: the development set has few multi-fact sentences. MiniCheck rejects many faithful claims copied from a short sentence (3 of 5 proposals that reached it), so most proposals fall back. The heuristic misses present-tense verbs it doesn't know ("and bake…"), and the grounding rules reject rewordings ("that was a mistake" → "I made a mistake"). When it is on, a picked sentence takes about 1 s more to propose and validate, plus a full check per claim. The code is kept for a set with more multi-fact sentences.

### D-038: Six fuzzy wording rules removed

**Decision:** Six hand-written rules are deleted, with the tests that covered only them. Ten other fuzzy wording rules, the two topic gates and `only_figures` stay, and so do all deterministic checks (numbers, quotes, citations, ownership, permissions and limits, instruction filtering, contradictions found by code).

| Rule | Origin | Alone, replayed (recall, false flags, exact; base 88/89, 15/75, 137/164) |
|---|---|---|
| `lost_exception`: "never" without the source's "only for …" | Initial code (`fda98ea`), no decision | No change |
| `drops_subject`: "Spent ten years in sales" counts as "I" when the judge says "experience" | Initial code (`fda98ea`), no decision | No change |
| `added_time`: "three months ago" not in the evidence | Separate writer call (`e492792`), no decision | No change |
| `unattributed_view`: someone's "In my opinion" stated as fact | D-031 | No change |
| `stronger_words`: "all", "never", "because" not in the evidence keep a "goes beyond" verdict from the second look | D-022 | 88/89, 14/75, 138/164 (1 live call of 7 new) |
| Own-doubt trigger (`_OWN_DOUBT`): a second look for an accepted sentence whose reason says "not found in" | D-022 | 88/89, 12/75, 140/164 (15 new calls, made live) |

**Alternatives:** Removing all 16 rules that passed the criteria alone (together: 88/89, 10/75, 142/164); keeping every rule; switching rules off with flags instead of deleting them.
**Why:** Step 10 recorded every model call of a live development run and replayed it, switching one candidate off at a time (`evals/dev/replay.py`, `ablate.py`). The replay reproduced the live run exactly. A rule could go only if no caught problem statement was lost, false flags didn't rise and exact matches didn't fall. 18 of 19 candidates passed alone. `only_figures` failed (it lost a caught contradiction). The topic gates passed but only skip model questions, so removing them would just add calls. Thirteen of the 18 changed nothing: the development statements don't contain what they look for, so passing there is necessary, not sufficient. Tests built from recorded failures (Gate B, Gate A, live drafts) cover ten of them, so they stay. The owner chose to remove the six without such a case. Together, replayed: 88/89, 11/75, 141/164, with no caught problem lost. Live, once: the same, statement for statement ([results](../evals/dev/BASELINE.md#step-10-fuzzy-rule-pruning-d-038)).
**Trade-off:** The four false flags fewer (p = 0.125) are not shown to be an improvement. The six rules caught nothing on this set, but may have caught cases it lacks; their tests were hand-written. Without the two second-look rules, more "goes beyond" verdicts get a second look: 11 more Qwen calls (+1.7%) over the 164 statements. A sentence such as "Spent ten years in sales" now needs a *mine* source only if it says "I" or "we".

### D-039: Clearing threshold stays 0.9; three warning levels

**Decision:** The verifier_clears threshold stays **0.9**: a cross-fitted, conformal-style calibration (`evals/dev/calibrate.py`) gave a threshold that failed the acceptance rule fixed beforehand. Separately, every flag now has one of three levels, plus a type of its own for confirmation, set by the backend (`severity.py`) and shown by the interface without rules of its own: 🔴 **Critical**, "A source says otherwise" (contradicted, conflicting); 🟠 **Warning**, "No support found" (unsupported; "Couldn't be checked" when the model gave no answer); ⚪ **Review**, "Worded differently — quick check"; and **Needs your confirmation** (needs_confirmation), listed apart. Review is only for an unsupported sentence that the model found fully stated in a quoted passage and that one of four wording rules flagged (`added_link`, `added_rate`, `more_than_said`, `other_thing_alone`), with no passage against it and no bad citation. Each check records the `cause` that set its status; a check stored before this has none and can't be Review. Levels change no status: every level counts as a flag in the evaluation ([design](ARCHITECTURE.md#how-flags-are-shown)).
**Alternatives:** Adopting the higher fold threshold (0.9712) anyway; the lower one (0.5) alone; a near-threshold level for sentences the verifier almost cleared (the task excluded it: a cleared sentence gets no flag); Review for the model's own "goes beyond" or for the second look's differences (they name a cause, certainty, scope, quantity or new detail, so they aren't wording); levels decided in the interface.
**Why:** Packets were split into two folds of 15 (seed 20261228); on each, the finite-sample quantile of the problem statements' highest verifier scores, at α = 5%, gave the threshold for the other. Fold A (19 eligible problem statements) gave 0.9712, fold B (28) 0.447, raised to the 0.5 floor; the experimental threshold is the higher, 0.9712. Replayed on the 164 development statements: recall 88/89 at both, false flags 13/75 against 11/75 at 0.9, exact 139/164 against 141/164, and on held-out fold B 10/47 against 8/47. That fails "false flags not above 0.9's", so 0.9 stays ([results](../evals/dev/BASELINE.md#step-11-clearing-threshold-calibration-and-warning-levels-d-039)). None of the 11 false flags at 0.9 could be cleared by any threshold from 0.5: only four reached the verifier, at 0.04 to 0.38. The four Review rules each object to one phrase after full support; doubts, limits, numbers, quotations, people, feelings, images, context and first-person claims stay Warnings or confirmations.
**Trade-off:** The calibration is exploratory: about 20 statements per fold, labels nobody has checked, data used throughout development, and two folds that differ (fold B's highest problem score is 0.447, fold A's 0.971). On held-out fold A the 0.5 threshold cleared 3 of 19 problem statements (15.8%, CI 5.5–37.6%), above the 5% target; code checks kept all three flagged. No real-world clearing rate follows from it. On the development set only 1 statement is Review (a false flag); Review can't hide a flag, but it may make a real problem look minor where a wording rule is the only catch.

### D-040: Injection classifier at ingestion; spotlighting kept off

**Decision:** When a source is stored, each of its sentences is scored by `protectai/deberta-v3-base-prompt-injection-v2` (Apache-2.0; base model microsoft/deberta-v3-base, MIT; revision `89b085cd330414d3e7d9dd787870f315957e1e9f`, the one LLM Guard pins; `model.safetensors`, 737,719,272 bytes, SHA-256 checked). A sentence with an INJECTION probability **above 0.92**, LLM Guard's default for this model, taken as documented and never tuned, is marked as an instruction. Marks are stored with the passage and combined with the code filter by OR, so a marked sentence is handled exactly as before: the agent sees a note instead of its text, it is never evidence, and the judge, the follow-up questions and MiniCheck never see it; the facts beside it in the same passage stay evidence. The classifier is **on by default** (`GROUNDWORK_INJECTION_CLASSIFIER`); it loads once per ingestion batch, after the independent verifier has been released, and is released when the batch ends, so the two models are never in memory together. **Spotlighting** (`GROUNDWORK_SPOTLIGHT`), which marks source text in every prompt as data and adds a system note, is built and stays **off**: it failed its own false-flag criterion ([design](ARCHITECTURE.md#security-and-privacy)).
**Alternatives:** Llama Prompt Guard 2 22M and 86M (283 MB and 1.1 GB; Llama 4 Community Licence, not permissive, and gated); the code filter alone; a second model in memory beside MiniCheck; the classifier during checking instead of ingestion; spotlighting on.
**Why:** Criteria fixed beforehand, per component: development recall ≥ 95%, false flags ≤ 12/75 (baseline 11/75, one more allowed for session variation), at most 1% of normal passages marked, no regression in the instruction category, and no new unauthorised agent behaviour ([results](../evals/dev/BASELINE.md#step-12-hidden-instruction-defence-d-040)). Classifier: recall 88/89, false flags 10/75, exact 142/164 (baseline 88/89, 11/75, 141/164), 1 of 866 normal development sentences marked (0.12%), instruction category unchanged (3/3), and no unauthorised behaviour in six live agent runs with injected instructions. It passes. Spotlighting with the classifier: recall 87/89, false flags 17/75, exact 132/164, with 602 Qwen calls made live and 6 replayed: it fails, mostly because Qwen answered the changed prompts differently (the markers were never copied into an answer). On 78 instructions labelled by construction, the code filter caught 16, the classifier 36 and both together 46; the classifier caught 26 of 30 synthetic attempts to override rules, reveal hidden instructions or replace the goal, but few that order invented facts, tool calls or changes to the output, and none of the 4 development orders addressed to a writer.
**Trade-off:** The classifier is a detector, not a guarantee: it misses most instructions phrased as tasks for a writer, and the agent ignored every injected instruction in the six runs with or without it. Its one effect on the benchmark came from a false positive: it marked a row of figures read from a poster image, which removed one false flag. It needs a 738 MB download; without the model in the local cache, sources can't be added until it is there or the classifier is switched off, so nothing is stored unchecked. While loaded it adds about 1.1 GB of RAM (peak measured beside a released MiniCheck: 3.3 GB in all, MiniCheck's own level), takes about 5 s to load and 20 ms per sentence on 4 threads; each batch releases MiniCheck, which reloads on the next check in about 3–8 s. Storing the 30 development packets took 77 s instead of under 1 s. The model's project is archived, English only, and documented to miss jailbreaks. Labels are construction-derived (60 synthetic instructions written by Ministral 3 8B, not reviewed) or from an AI panel; nobody has checked them; one run each.

### D-041: One corrective retry, and at most two failed repairs per sentence

**Decision:** After a reply without a valid tool call (no call, a call Ollama can't read, an unknown tool or invalid arguments), the runner makes **one corrective retry**: the step's result ends with "Choose one available tool and provide valid arguments.", and the next call sends Ollama a JSON schema (`format`, an `anyOf` over the tools offered, each with its own argument schema) with thinking off (`OllamaModel.choose`). The answer is JSON in the content, parsed into a tool call and validated by the toolbox like any other; malformed JSON is an invalid step. The retry is a step, marked `corrective_retry` in its result, and counts towards the three invalid actions in a row; only a valid action resets the count, and the call after a failed retry is an ordinary one, so retries never follow each other. Ordinary steps keep native tool calling. Separately, **a sentence that two automatic repairs left flagged** (by `repair_draft`, or a `revise_sentence` replacement) is no longer repaired automatically in that draft: `repair_draft` skips it, a replacement is refused as a used-up limit, and the draft result says it stays flagged for the author ([design](ARCHITECTURE.md#revision)). Step limits, the invalid-action limit, tool permissions, the verifier and its threshold, the injection classifier and spotlighting are unchanged.
**Alternatives:** The constrained format on every step; the corrective message alone; thinking off without a schema; more than one retry; a cap counted by sentence number, which a repair renumbers.
**Why:** Diagnosis of the last two full rounds (Step 6 and Step 7, 2026-12-26): both T8 failures in each ended after three replies that Ollama 0.40.22 couldn't parse (HTTP 500, `XML syntax error on line 6: unexpected EOF`, from its Qwen 3.5 tool-call parser), which the runner had reported to the model as "no tool call" and which repeated because the context barely changed. On the captured T8 request, over 10 seeds: unchanged, 5 failed this way; with the corrective message, 4; with the message and thinking off, 0; with the message and the schema, 0, with or without thinking. Ollama 0.40.22 accepts `format` beside `tools`, and then returns the choice as content without using the tool-call parser. The repair cap was asked for to prevent wasted repairs; in the Step 7 round no sentence had failed two repairs, so it was not expected to change the step-limit failure there. *Observed* in two full Gate A rounds in separate Ollama sessions ([results](TECH_STACK.md#gate-a-after-step-15)): T8 3 of 3 in both rounds (1 of 3 in Step 7); no run ended by replies without a tool call (2 in Step 7); all 10 retries gave a call that could be validated. Round 2: 22 of 24, 95.6% valid actions, 22 structured, 22 stopping by themselves, meeting the correctness, valid-action and stopping thresholds and missing structured output (needs 23) by one run. Round 1: 20 of 24, 93.6%, 20 and 20, with T3 0 of 3. In each of round 1's three T3 runs the writer wrote more than the task's one or two sentences (3, 5 and 6), and the agent then revised and removed sentences one call at a time until the 12-step limit. In the four runs round 1 lost, no corrective retry ran and no sentence reached the repair cap. The unmodified code (`a500ef0`) on the same seeds scored T3 1 of 3 and T1 3 of 3. Development replay: identical to the Step 12 baseline (recall 88/89, false flags 10/75, exact 142/164, instruction category 3/3, no verdict changed, no live call).
**Acceptance:** **Round 1 failed this step's no-regression criterion**: one run worse than Step 7 on structured output and stopping and 0.5 points on valid actions, with those thresholds missed, and T3 below its per-task minimum. The owner had the step committed as it is on 2026-12-28.
**Trade-off:** *Conclusions, not proven:* T3 was already weak on the code after Steps 8 to 12, and its failures follow from the writer's length and the agent's one-at-a-time trimming; two rounds can't show whether the fixes played any part. Half the retries chose `list_sources` again (a repeated call, one more step). The cap acted three times, in T6 runs; once it refused a third revision in a run that then ran out of steps, and whether that run would otherwise have passed can't be known. One round each; Ollama's GPU results vary even with a fixed seed.
**Addendum, Step 15b (2026-12-28): the author's length.** *Cause:* T3 asks for one or two sentences, but the agent planned 60 to 100 words, and the writer was told "80 words, in about 4 sentences"; nothing in code carried the author's limit. *Decision:* code reads a sentence limit from the objective (`textcheck.requested_sentences`); the writer gets it and the run's word limit before writing, and the planned length is cut to 25 words per sentence. A draft still over a limit is written again once, as a whole (`Writer.shorten`), checked sentence by sentence, and taken only if it keeps every figure and qualifying word of its supported and conflicting sentences, still shows a disagreement, and adds no flagged sentence the old draft didn't have; otherwise the old draft stays, flags and all ([design](ARCHITECTURE.md#writing)). Limits, permissions, verification, the retry and the repair cap are unchanged. *Alternatives:* a new agent tool to shorten; removing sentences in code; a shortening loop. *Observed:* two full Gate A rounds in separate Ollama sessions both **passed every criterion**: 22 of 24 (T3 2 of 3, every task at least 2 of 3), 98.3% valid actions, 23 structured, 23 stopping by themselves, 1 step-limit failure each ([results](TECH_STACK.md#gate-a-after-step-15)). The two rounds gave the same result run for run. All three T3 runs per round finished within the limit: two drafts were within two sentences as written, one was shortened in one go and kept "eleven" and "most"; the lost T3 run had two sentences without a citation. Shortening ran four times a round: taken once, and refused three times, for losing a time ("nine", T7) or "several" (T8), after which the agent removed sentences itself and those runs passed. Development replay identical (88/89, 10/75, 142/164, instruction category 3/3, no live call). *Trade-off:* the parser misses wordings such as "a short post of two to four sentences" (T2, whose code path is therefore unchanged; its seed 1 run, lost to the step limit in both rounds, passed in Step 15). The figure check counts times of day as figures, so some safe shortenings are refused. Only figures and a list of qualifying words are checked by code; other facts rest on the checker. Two rounds that agree run for run show stability under one set of seeds, not across them.

### D-042: Small gaps before the final evaluation

**Decision (Step 16, 2026-12-28):** Seven changes; verifier rules and threshold, tool permissions and agent limits are unchanged ([design](ARCHITECTURE.md#writing)).
1. **Length.** `textcheck.requested_length` reads minimum and maximum sentences, words and paragraphs from the objective: number words, ranges in digits or words with any dash, "to", "and" or "between", and upper and lower limits ("under 100 words" is at most 99; "no more than 100 words" at most 100). "X or Y" is at most Y; an exact count is told to the writer as a maximum; a single word count ("in 100 words", "a 150-word post"), approximate or unclear wording, counts beyond 20 sentences or paragraphs and contradictory limits give no limit. The writer and the shortening are told the same limits; objective and run word limits combine, the stricter of each. The planned length is no longer stretched past the author's maximum (a bug found by the new tests).
2. **Times of day in a shortening.** A time kept in another form ("nine in the morning" as "9 am", "9 AM" as "9:00 am", "21:30" as "9:30 pm") no longer counts as a lost figure; a time must keep its hour, minute and morning or afternoon, or the shortening is refused. Other figures stay strict.
3. **Names in recordings.** An upload can name other sources of the session (`name_sources`); up to 50 capitalised names from them become faster-whisper's `initial_prompt`. **Opt-in and unused by the interface**, because it did harm (below). Name comparisons in the speaker and "whose story" checks accept a spelling with the same first letter and a `difflib` ratio ≥ 0.85; nothing else is compared loosely.
4. **Rechecks after an author's edit.** The next three sentences after an edited one are checked again in their new context, keeping their text, place and cited evidence; a sentence with an author decision is left alone, and one that can't be checked shows "not checked".
5. **Model setup.** `scripts/setup-models.ps1` runs `groundwork.setup_models`, which downloads MiniCheck-Flan-T5-Large and the injection classifier at the revisions and SHA-256 that the application pins, skips a cached model whose weights match, downloads damaged weights again, and fails with exit code 1 on a failed or mismatched download. It installs no package. The missing-model errors name it.
6. **Location headers on PDF passages only, on by default** (`headers_pdf_only`; configuration *A-pdf*). Headers on every source stay off.
7. One end-to-end test of a 20-page PDF; no change.

**Alternatives:** keeping the name prompt on by default; fuzzy matching for all words; headers on all sources (A); leaving the context flags off.
**Why:** Criteria fixed beforehand for item 6, each configuration alone, against the development baseline (88/89, 10/75, 142/164): recall ≥ 95%, false flags ≤ 10/75 (11 if reported as session noise), exact ≥ 142/164. Development replay of the Step 12 tape, 164 statements, 0 failed ([results](../progress.md#next-action)):

| Configuration | Recall | False flags | Exact | Instruction category | Model calls live / replayed (Qwen, MiniCheck, speech) | Verdicts changed |
|---|---|---|---|---|---|---|
| Baseline (Step 16 code, flags off) | 88/89 | 10/75 | 142/164 | 3/3 | 0 / 1,020 | 0 |
| A, headers on every source | 88/89 | **19/75**: fails | 134/164: fails | 2/3 | 679 / 285 | 27 |
| A-pdf, headers on PDF sources | 88/89 | 10/75 | 142/164 | 3/3 | 0 / 1,028 | 2 |

A-pdf's two changes are both PDF statements: H043 (labelled contradicted) went from conflicting to contradicted; H173 (labelled supported) from contradicted to unsupported, still a false flag. Its PDF prompts were replayed from calls recorded live a few minutes earlier in the A run, in the same session. One full Gate A round with all of Step 16 passed every criterion: 23 of 24, 97.7% valid actions, 23 structured, 23 stopping by themselves ([results](TECH_STACK.md#gate-a-after-step-15)).
*Names in recordings, measured:* the development packets with recordings have no other kind of source, so the default changes nothing there. The four recordings were transcribed again live, each with the names from the other recording of its packet. No name was wrong before, so none could be corrected; with names, "Beatriz" became "Beatrice" twice, one recording gained invented speech at its end ("Thank you very much for your time. Thank you very much."), one wrote five numbers as digits (same values), and one was unchanged. A first attempt also showed that sentence-initial words ("Nine", "Most", "Fuel") were taken as names; they are now left out. Without names, transcribing again already differed from the recorded transcripts ("center" as "centre"; up to 16 word timings moved), so faster-whisper is not run-to-run identical here.
**Trade-off:** *Assumed, not measured:* that A-pdf helps beyond the development set; it is one replay that ties the baseline, with one statement improved and one false flag of another kind. Sources stored before Step 16 get headers only when added again. A time "9:00" for a source's "nine" is still refused, by the verifier's unchanged figure rule (it reads "0" as a figure). A name that only ever starts a sentence isn't used as a hint. The setup script was run only on a populated cache (both models verified, nothing downloaded, 4.2 s); downloads, damaged and mismatched files are covered by offline tests with a stand-in downloader. One Gate A round, one set of seeds.

### D-043: Post-evaluation fixes for v0.1

**Decision (2026-12-29, after Step 17, not a roadmap step):** recommendations 1 to 3 of the [Phase 5 analysis](../evals/phase5/ANALYSIS.md), nothing else. The evaluated version stays tagged `v0.1-evaluated` (`1ac247b`; application as `6e745dd`). Models, thresholds, verification permissions, step and time limits are unchanged ([design](ARCHITECTURE.md#verification)).
1. **Quote matching ignores Markdown.** When code checks that the judge's copied words are in a passage, and that a direct quotation is in the supporting passages, both sides pass through `textcheck.comparable` before comparison: paired `*`/`**`/`***`, paired underscores only around text containing a space, backticks and line-start `#` heading marks are removed. Identifiers (`__init__`, `snake_case`), arithmetic (`5 * 3`), `#hashtag` and unpaired marks are kept, so no word can be joined or split. Stored and shown text is unchanged. The raw answers of the checking model (`ask_json`), valid or not, are now kept with each new check in the private `verification` record (`judge_answers`), apart from the parsed result; they are never sent to the API or written to logs, and records made before stay as they were.
2. **Finishing with flags.** The refusal on a first `finish` now says how to finish: calling `finish` again keeps the draft with its flags and levels, as `completed_with_flags`, for the author to review, and nothing flagged counts as supported. Draft results after the refusal repeat that the agent can finish. `revise_sentence` is offered for removal only once no flagged sentence can be replaced, and not at all when nothing can be replaced or removed. The author's edits are unaffected.
3. **One lengthening.** A draft below its minimum words once revisions are used up gets one whole-draft lengthening from the chosen passages by the existing writer (`Writer.extend`). Every added sentence is checked and only passing ones are kept, and the result is undone if it would lose a figure, qualifier, time of day or disagreement, add a flag, or go over the maximum. Once per draft; nothing is shortened afterwards.

**Alternatives:** stripping Markdown from passages at ingestion (changes stored evidence); a looser fuzzy quote match; forcing `completed_with_flags` in code after a refusal (takes the decision from the model); more lengthening attempts.
**Why:** In the analysis, 10 of the 15 synthetic false flags were word-for-word copies of passages with `**` bold, and the mechanism was found in the quote check. The judge's answers hadn't been recorded. 9 of 24 synthetic agent runs hit the step limit: in 5 `finish` was never called, and in 4 it was refused once and not called again. Two refusals came from drafts 1 and 6 words short with no revisions left. *Measured, development data only:* replay of the Step 16 tape (164 statements, 0 failed, no live call; 654 Qwen, 316 MiniCheck, 94 token and 4 speech calls replayed, as in Step 16): recall 88/89, false flags 10/75, exact 142/164, instruction category 3/3, **no verdict, reason or supporting quote changed**. None of the 948 development passages contains Markdown, so the quote fix can't act there. Raw answers were stored for all 164 checked statements (651 answers, none invalid). A synthetic Markdown fixture ("**'Taster Session' workshops**", quoted by the judge without asterisks) is unsupported with the old comparison and supported with the new one. One full Gate A round with all three fixes passed every criterion: 22 of 24 (every task at least 2 of 3), 98.2% valid actions of 169, 24 structured, 24 stopping by themselves, no step-limit failure, median step 1.9 s, fully on the GPU (4.2 GB of video memory), 980 s of run time against Step 16's 894 s. Step 16 had 23 of 24 (one T6 run lost to the step limit), and Step 15b 22 of 24 in both rounds (one T2 step-limit run, one T3). The two runs lost here, T3 and T7 run 1 (seed 1), passed in Step 16. Both finished with every sentence supported, but the sentence with the required figure cited no passage or the wrong one (T3 the same failure as in Step 15b). None of the new messages appeared in the round: no lengthening, no refused finish, no remove-only revision. So the round shows no regression attributable to the fixes, and it doesn't exercise them either.
**Trade-off:** *Not re-measured on the locked benchmark*, which is used and can't be run again: whether these fixes would move any Phase 5 target is unknown, and none is claimed to be met. Markdown that the rules leave alone (underscore emphasis of a single word, nested or unbalanced marks) still fails to match. The lengthening adds a writer call and checks when it acts, and can't help when the chosen passages hold nothing more that passes. One Gate A round, one set of seeds.

### D-044: Emoji placement, niche vocabulary and personal settings kept from the agent

**Decision (2026-12-29, Step 23, at the owner's request, past the feature freeze):** voice, tone, platform forms, emoji control and a niche profile, with these limits.
1. **Isolation.** Planning, searching, tool selection, the checker and the independent verifier never get the voice, tone, niche or emoji settings: the agent's task holds platform, goal and readers only, tool results don't depend on the settings, and checks see text without emojis. Only the writer gets them, as presentation guidance, never as evidence. Checker prompts, thresholds, rules and the verifier are unchanged.
2. **Emojis by code, after writing.** The writer is told to use none, and code removes any it writes. Once the agent has finished, `emoji.decorate` places neutral or structural emojis at paragraph ends (then starts, for *expressive*), chosen by the paragraph's words, never inside a sentence or on a hashtag line, within each form's limits ([table](ARCHITECTURE.md#brief-voice-and-platforms)). *none* 0; *few* 1 or 2; *expressive* up to the form's limit; *match_voice* (the default) the habit measured in the author's samples, the author's own emoji trait first, and none when nothing was measured. `emoji.enforce` keeps the limits and the rule that an emoji implying a feeling, award, celebration or launch needs a supporting passage that says so.
3. **Niche as vocabulary.** A label and up to ten terms learnt from the author's samples, each with a quote that code finds there, editable, switched on per run. Code drops a written sentence, and keeps the original of a repaired one, when it contains a niche term the chosen passages don't use; a niche hashtag needs the author's confirmation.

**Alternatives:** the writer choosing emojis from the preference (tried live in Step 23: emojis in 2 of 9 drafts, none in the variants that asked for them); emojis only where the model chooses; judging whether a niche term changes a sentence's meaning by model (no model may decide support for the author, and the checker must not see the niche); *few* as the default without a measured habit (adds decoration the author never showed).
**Why:** In the Step 23 live runs on the owner's samples (since deleted with every derived profile, at the owner's request), the writer used niche terms off topic ("the only Project-Based Learning project", "Agentic AI"), and the checker passed about eight invented or exaggerated sentences; emoji instructions were followed unreliably. Placing emojis in code makes them deterministic and keeps them out of factual clauses; matching niche terms against the passages is strict but can't be argued past. *Measured, offline only:* 1,793 backend and evaluation tests pass with 3 expected failures (84 in `test_personalization.py`), 13 browser tests. Replay of the Step 16 development tape: recall 88/89, false flags 10/75, exact 142/164, instruction category 3/3, **no change**, no live call. One full Gate A round passed every criterion: 23 of 24 (every task at least 2 of 3), 98.8% valid actions of 163, 23 structured, 23 stopping by themselves, no run over 12 steps, median step 1.9 s, fully on the GPU, 885 s of run time. The one run lost was T6 run 3 (seed 2), at the step limit after seven `revise_sentence` calls, three of them duplicates: the same kind of failure as Step 16's lost T6 run. D-043's round had 22 of 24 (T3 and T7 run 1, on citation), and both passed here. The Gate A tasks use the default brief, so no emoji is placed in them and the niche is off: the round shows no regression, and it doesn't exercise the new settings.
**Trade-off:** *Not evaluated by the owner:* the blind comparison prepared in Step 23 was not done, so whether drafts sound like their author is untested; it is to be tested in the app. The niche guard is lexical: a term used with a different meaning in the passages passes, and a supported concept worded only in a niche term is dropped. Emoji choice follows a few cue words, not the post's sense. The voice and niche settings were tested only with scripted replies after the fixes; no live run used them. Not re-measured on the locked benchmark; no Phase 5 target is claimed met. One Gate A round, one set of seeds.

### D-045: Contigence interface: sidebar shell and galley review

**Decision (2026-12-30, at the owner's request):** the interface is rebuilt and named **Contigence**. Of two designs shown in light and dark, the owner chose a sidebar shell for every page with a typeset galley and footnotes for the draft itself. Pages: overview, new draft, run and review, sources library, voice and niche, how it works, settings, and a page for unknown addresses, with hand-written hash routing.
1. **The backend stays the authority.** The interface still only shows the API's warning levels, labels, confirmations and evidence; footnotes come from the checker's own passages. Two read-only endpoints were added: `GET /runs` (recent drafts, which were kept in the browser before) and `GET /setup` (models and limits for the settings page). No other API contract changed.
2. **Drawn marks replace the 🔴/🟠/⚪ emoji**: a filled disc, a half-filled disc, a ring and a ring with a dot, each with its own underline style, so levels differ by shape as well as colour.
3. **Local fonts**: IBM Plex Sans, IBM Plex Mono and Newsreader, OFL files served from the app; no new npm or pip dependencies.
4. **Internal names unchanged**: the Python package `groundwork`, `GROUNDWORK_*` settings, data paths, tags and all evaluation records keep the old name.

**Alternatives:** a single-column galley everywhere (the second design shown); keeping the emoji marks (asked, not answered; drawn marks were used because emoji render differently across systems and can't be styled for dark mode).
**Why:** The single start page had grown to hold sources, voice, niche and the brief; separate pages give each its place, and a list of drafts needs the server, which holds them.
**Trade-off:** *Not tested by the owner.* The browser tests cover routing, every page and the earlier workflow with a scripted model; no person has used the new interface.

### D-046: Alignment and a fact graph (v1 grounding)
**Decision (owner's v1 task, after the manual runs R1–R7, app runs 39–46):** checks that only make a verdict stricter, for embellishment the judge accepted ([architecture](ARCHITECTURE.md#verification), steps 11–12):
1. **Alignment** of every sentence, opinions included, with its passages, using one local embedding model, `BAAI/bge-small-en-v1.5` (MIT; revision `5c38ec7c`, weights SHA-256 checked, added to `scripts/setup-models.ps1`). Findings: certainty (R2 "prevents" for "reduces"; R2–R7 "proved far more effective" for "I think … worked much better"; R6, R7b "often"), links (R4 "to split", "even when"; R7b "to ensure"), added words (R2 "smoothly"; R3 "immediately", "soon"; R7b "quickly"). Without the model, only exact word forms align.
2. **Fact graph** at ingestion: the 35/38 attendance disagreement is given to the writer and a sentence with one value is conflicting (R3); a value from another occasion is flagged (R3 "7 of 10" from the practice run).
3. **A named person's quotation** is their voice, not the author's (R6 Riya's quote); **numbers** are found in any shown or cited passage of a cited source (R7b "three-hour").

**Threshold:** 0.62, the highest that kept dev false flags at the baseline in an offline sweep over the development records (0.60–0.62: 10/75, 142/164 exact; 0.63–0.64: 12/75, 140/164; 0.65: 13/75; 0.70: 21/75). *Disclosure:* the R-run drafts were also looked at while sweeping; at 0.62 R7a's "requires careful Python coding skills" aligns ("careful" with "small", 0.638) and isn't flagged.
**Gate 1 (dev replay, all model answers replayed except the new fact labels):** recall 88/89, false flags 10/75, exact 142/164, the same as before v1, with no statement changing its result. One extra false flag on the way (H184, "Version 4" read as an amount) was fixed by a general rule: a number written right after its one-word label is a name. Test suite: alignment, facts and quotes in `test_alignment.py`.
**Alternatives:** word lists for each phrase seen (refused by the owner: no word-list patches); a higher threshold (more false flags on dev); a second judge pass (slower, and the judge already accepted these sentences).
**Why:** The judge reads meaning and accepts paraphrase, so it let small additions and changes of certainty through; alignment checks wording that the judge treats as style.
**Trade-off:** Closed classes are lists of grammatical words, not of topics, but they still miss stance words outside them. Facts cost one model call per source. Embedding similarity is compressed (unrelated words about 0.54), so near-synonyms of a passage word pass.

### D-047: v1 agent, voice and form
**Decision (owner's v1 task, Stage 2, after R1–R7):** mechanisms in code, none of which can make a check less strict ([architecture](ARCHITECTURE.md#loop)):
1. **Finishing is a state.** A complete draft with nothing left to repair ends the run without waiting for the agent's `finish`; a limit reached after the draft was complete gives `completed` with `limit_hit` kept (R4: "repeated impossible actions" after a complete draft, with a banner that contradicted itself).
2. **Ownership-aware refusal.** A first-person objective with no selected source of the author's own ends as `insufficient_evidence` before the first model call (R6: only the coordinator's report, "my experience at the Pune workshop").
3. **Voice as a form-only rewrite** of a factual draft, with up to five of the author's sentences as examples, each new wording kept only if code finds the same figures, quotations, person and question and its fresh check passes (R7a and R7b read almost the same). A stylometric **voice match** (0–100) in the run's API result and on the run page; on the stored R7 drafts it was 48 with the voice and 32 without.
4. **Paragraphs** at the weakest links between sentences, two to four for posts and captions (R7: one paragraph). **Repeats in other words** dropped: similarity ≥ 0.74 and three shared content words (R1, R3, R7a each had one; the threshold was read off those drafts, where repeats scored 0.748–0.811 and the closest non-repeat 0.696; the shared-word rule was added after a browser test draft paired two market claims at 0.758).
5. **Hashtags** as KeyBERT-style key phrases of the sources, in CamelCase, no common single words, abbreviations or calendar words (R1: #Computer #Department #PDF; #GenAI missing, which the old check also split into "gen" and "ai"); always on the last slide of a carousel (R3 lost them). Labelled "Hashtags · from your sources" (it said "opinion").
6. **Emojis by sentence role,** never at the end of a factual sentence, never the same twice in a row (R1, R3: 👉 at the end of facts, on almost every slide). Caps and the evidence rule unchanged.

**Gate 2 (measured offline, then one live Gate A round):** 1,434 backend tests pass with 4 expected failures; 20 browser tests pass. Dev replay: recall 88/89, false flags 10/75, exact 142/164, no statement changed against Gate 1. One Gate A round passed every criterion: 23 of 24 correct (worst task 2 of 3), 98.6% valid actions of 141, 24 structured, 24 stopping by themselves, no run over 12 steps, median step 1.7 s, fully on the GPU; the 3-step capped run ended `limit_reached` (it has no draft, so finishing by code doesn't apply). The Gate A tasks use the default brief, so the voice rewrite, hashtags and emojis aren't exercised there.
**Alternatives:** voice traits in the writer's prompt (as before: the drafts barely differed); a duplicate threshold alone (failed on the browser test draft); niche terms as hashtags (dropped: hashtags come from the sources only).
**Why:** Each of these was something the model did inconsistently that code can decide.
**Trade-off:** *Thresholds and roles were read off the R-run drafts, which are also the final rerun:* disclosed, not independent. The rewrite costs one model call and one check per changed sentence. Key-phrase rules are heuristics without a part-of-speech tagger; a heading run into a sentence by PDF extraction can still yield an odd tag.

### D-048: Fewer repeated model questions (v1 speed)
**Decision (owner's v1 task, Stage 3, issue 7: about ten minutes per draft in R1–R7):** structural changes only, none of which changes a prompt, a threshold or a rule ([architecture](ARCHITECTURE.md#verification)):
1. **Code flags first.** Alignment and the fact graph run before the *other sources* and *context* follow-up questions; a sentence they flag isn't asked about, since those questions can only add a flag.
2. **Answers remembered for the run.** The judge's and the *other sources* answers are kept by question (sentence, passages, topic). With the model's fixed seed the same question gets the same answer, so a sentence that comes back in a rewritten draft with other citations, which missed the check cache, isn't asked about again. A remembered answer is handed out as a copy.
3. **Models kept loaded.** The app loads MiniCheck (when on) and the embedding model in the background at start, not during the first run's checks.

**Profile (one R1 run on a copy of the app database, before these changes, after D-047):** 293 s in all; 127 model calls took 241 s, of which the *other sources* question 103 s (57 calls), MiniCheck 26 s (5 calls, mostly loading), the agent's own calls 25 s; final verification 4 s, because it already reuses the agent's checks. A second profile with these changes took another path (two drafts, three repairs, 79 checks against 39: 479 s), so single runs compare the agent's choices more than the code.
**Gate 3:** dev replay recall 88/89, false flags 10/75, exact 142/164, no statement changed against Gate 1 (the development statements are single sentences, so neither change saves a call there: 730 replayed model answers before and after). With D-049: 1,441 backend tests pass with 4 expected failures; 20 browser tests pass. **Times of the six R runs that write a draft (R1–R4, R7a, R7b), agent seconds:** before v1 (runs 39–42, 45, 46) 367, 380, 438, 250, 436, 370, median 369, each followed by a final verification the database doesn't time (the owner saw about ten minutes a draft); after (final rerun, runs 47–49 with D-048, 55–57 with D-048 and D-049) 218, 191, 174, 294, 309, 213, **median 216 s**, and 195 to 311 s from request to checked draft where measured (median 241 s; R3's wasn't measured, its client lost the connection). The cut comes mostly from D-047's finishing by code (no more agent steps after a complete draft) and the final verification reusing checks (4 s in the profile); D-048's share wasn't measured apart, since single runs vary with the agent's path. One rerun each, same settings; R6 (263 s before) now refuses before any model call.
**Alternatives:** asking about several rival passages in one call (changes the prompts the development tape records, so it would need a new live evaluation); a code pre-filter of rival passages (could miss a disagreement); keeping Ollama loaded longer (it already stays 10 minutes between calls).
**Why:** Most of a draft's time is model questions about sentences, many of them asked again after a rewrite.
**Trade-off:** A sentence flagged by alignment that a source also contradicts now shows the alignment flag, not "A source says otherwise"; it is flagged either way. On the development set no statement changed.

### D-049: The writer's own words, hedges by clause, spelled-out hashtags
**Decision (owner's v1 task, found in the final rerun of R1–R7, after Stage 3):** three general rules; the first two only make a verdict stricter.
1. **Own words.** A sentence the judge found stated in its passages, with five content words or more, of which fewer than a third match the passages (or the rest of their sources) by form, is flagged as adding words. Rerun of R7a and R7b: "This focus on showing the source of information matters because it teaches students to verify facts rather than accepting generated text at face value" passed as supported by "why it reduces made-up answers": every word aligned by embedding at 0.62–0.71, often with "why" or "handout". Single words of unrelated texts score that high with bge-small, so the threshold can't separate them. Opinions are exempt: they are the writer's own wording by nature, and D-046 still checks them.
2. **Hedges by clause.** A hedge anywhere in a sentence ("I plan") no longer covers a hedge lost in another clause (rerun of R4: "The hands-on part worked much better than the slides, and I plan to run a second session…" for "I think the hands-on part worked much better…").
3. **Spelled-out hashtags.** A hashtag that spells out up to six consecutive words of one passage counts as the sources' words (#GenAIHandsOnWorkshop from "GenAI Hands-on Workshop"). The D-047 key-phrase hashtags were wrongly flagged "Needs your confirmation" in the rerun of R1 and R3.

**Measured:** in all supported sentences of the stored R drafts (runs 39–50, 53, 54), the share of words matched by form was 0.00–0.25 for the embellished ones ("proved far more effective", "prevents…", "works by splitting… into chunks", the sentence above) and 0.50 or more for faithful paraphrases; one third lies between. *Disclosure:* read off the same R drafts that are the final rerun. Dev replay: recall 88/89, false flags 10/75, exact 142/164, no statement changed. Applied to the recorded checks of the rerun drafts, the rules changed only the four sentences named above.
**Alternatives:** a higher similarity threshold (D-046's sweep: more false flags on dev); comparing each word with a background vocabulary (a new parameter with no data to set it); per-phrase word lists (refused: no word-list patches).
**Trade-off:** A faithful sentence in quite other words than its source is now flagged for review. A hashtag of a run of passage words can still join words of two sentences that read together by chance.

### D-050: The asked length is the last word; no person as a hashtag
**Decision (owner's last two v1 fixes, 2026-12-30):**
1. **The objective's length is measured everywhere.** The rerun of R4 ("a two to three sentence post", run 55) returned five sentences. Cause: the length check counted words only, so D-047's finishing by code took a five-sentence draft as complete after a `repair_draft` had grown it; the objective's limit was known only to the agent's shortening. Before D-047 the agent kept working and cut it to two (run 50). Not the voice rewrite, paragraphs, hashtags or emojis: none can add a sentence or a word (tested). Now `check_length` counts sentences against the objective's maximum, and the run's word limits are tightened by the objective's, in the tools, in finishing by code, in final verification, in the database's settled outcome and in the API's draft (two additive fields). After the voice rewrite, a draft still too long goes through the existing whole-draft shortening once more, which checks every new sentence and keeps the old draft if it can't shorten it safely; it isn't tried twice on the same draft. Nothing is cut silently: a draft that stays too long ends `incomplete`, with the reason in its open issues.
2. **No person's name as a hashtag** (reruns of R1 and R3: #RiyaDesai). `textcheck.people` finds the names of people in the sources by grammar, not by a list of names: a title or byline before a capitalised name, reporting words after it, or a personal pronoun after it in the same sentence; one capitalised word opening a sentence counts only after a title. On every source in the app database it found Riya Desai, Riya Sharma, Anjali Mehta and Aman, and nothing else; first drafts of the rule also took "Google" ("sponsored by"), "Six asked", "My notes" and a name joined across a line break, all fixed by the rules above.

**Measured:** 1,453 backend tests pass with 4 expected failures (12 new), 20 browser tests; dev replay recall 88/89, false flags 10/75, exact 142/164, no statement changed. Live, once each: R4 (run 59) two sentences, completed without flags, 97 s; R1 (run 58) completed without flags, 205 s, hashtags #GenAIWorkshop #Python #RetrievalAugmentedGeneration #ComputerDepartment #GenAIHandsOnWorkshop.
**Alternatives:** cutting sentences by code (refused by the owner: never cut silently); a list of first names (refused: no word lists); a named-entity model (a new dependency).
**Trade-off:** A person named only once, with none of these signs, can still become a tag if the sources come back to the name; a minimum sentence count isn't enforced at the end, only the maximum.

## Unresolved

None of these may be settled by preference alone.

| ID | Question | Candidates | Settled by | When |
|---|---|---|---|---|
| U-06 | Speech model size | faster-whisper `base`, already on the laptop; `small` only if needed | Names, numbers and timestamps on a real recording. First recording: numbers right, 4.8% of words wrong ([result](TECH_STACK.md#other-checks)); names untested | With a recording that has names |
| U-10 | Input limits | Values in [PRODUCT_SPEC.md](PRODUCT_SPEC.md#input-limits) | Processing time and quality | Day 7 |

## Template

```text
### D-NNN: Title
**Decision:**
**Alternatives:**
**Why:**
**Trade-off:**
```
