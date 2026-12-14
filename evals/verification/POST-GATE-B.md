# Claims that a source takes back: regression evidence after Gate B

2026-12-14, with the change in [D-024](../../docs/DECISIONS.md#d-024-a-claim-that-its-source-takes-back-isnt-support). This is **not** a Gate B result and not a score: the rule was written while looking at these sentences. Gate B's data, labels and results are unchanged.

**Problem.** A fictional PDF lists claims that it does not establish, such as "The tracker caused a 40% productivity increase. Not established; no productivity percentage was calculated." The judge quoted such a claim as support for itself.

**Unstable answers.** With the same question, temperature 0 and a fixed seed, the answer changed with what the model had processed before. Before the change, the 40% claim came out as conflicting or unsupported in these repeats and as supported in the owner's test; the 500-user claim came out as conflicting or supported. One repeat of a check therefore proves little.

**Method.** Each sentence was checked by the real verifier and `qwen3.5:4b` in five different orders, each from a freshly loaded model.

| Sentence | Expected | After the change |
|---|---|---|
| The tracker caused a 40% increase in productivity. | unsupported | 5 of 5 |
| The pilot included 500 users. | unsupported | 5 of 5 |
| The tracker caused a big productivity increase. | unsupported | 5 of 5 |
| I have successfully implemented this system across 50 companies. | contradicted | 5 of 5 |
| The pilot proves this approach works for every small business. | contradicted or unsupported | 4 contradicted, 1 unsupported |
| The median time fell from 48 to 30 hours. | conflicting | 5 of 5 |
| The same, "though a later note suggests 36 hours" | supported | 5 of 5 |
| There's a discrepancy: the pilot showed 30 hours, but a later note suggests 36 hours. | supported | 5 of 5 |
| Five other true sentences from the PDF | supported | 25 of 25 |
| The document doesn't establish that the tracker raised productivity by 40%. | supported | **4 of 5**; once conflicting, by the judge and not by this rule |

**A side effect found and fixed.** The first version of the rule flagged "The document describes one 12-person team" in 3 of 5 orders, because the judge had also quoted the unrelated 500-user claim. The rule now applies only if the sentence relies on the claim.

**Effect on Gate B.** None is possible: the rule acts only on claims that are taken back, and none of the 515 passages in the three Gate B datasets is one. This also means that Gate B never tested this case.

**Gate A repeated** with the original tasks and seeds: 24 of 24 runs correct, every criterion passed, 97.4% of 154 actions valid. The final check flagged 1 of 37 sentences, wrongly: it called a true sentence about a venue conflicting. The rule can't have caused this, because no Gate A source takes a claim back.

**Decided by the owner:** a sentence that reports both 30 and 36 hours stays supported; one that gives only one of them is conflicting.

The rule's tests are in `backend/tests/test_taken_back.py`.
