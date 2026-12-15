# Remediation evaluation: protocol

Written before the first run. It tests the fixes made after the Day 11 final evaluation. It doesn't replace that evaluation, and it can't show that the Day 11 targets are met.

## Material

`content_remediation.py` and `sources_remediation/`: four new fictional subjects (a play, reusable cups, a robotics club, a hedgehog station), each with a source of the author's and one by somebody else. Text files only, because the fixes don't touch how files are read.

- 80 statements: context (22), conflict (22), instruction (12) and ordinary (24). Of these, 34 should be flagged and 46 should be accepted.
- 12 writing items with complete evidence.
- 8 agent tasks.

The labels, the decisive passages and the criteria were fixed before the run.

**Limits of this test.** The AI assistant that wrote the fixes also wrote the material and the labels and judges the posts. It knew the checker's weaknesses. Nobody has verified labels or judgements independently.

## What is measured

| Stage | How |
|---|---|
| Retrieval | For each statement: were all decisive passages in at least one question to the model? |
| Generation | Two or three sentences from complete evidence, no tools, 3 seeds, thinking off. Judged by hand. |
| Verification | Statements in two orders. False negative: a problem is accepted. False positive: a correct sentence is flagged. |
| End to end | Tasks with 3 seeds, the product's settings and limits. Judged by hand. |

Two versions run on the same material: **before** (the Day 10 version that Day 11 tested) and **after** (with the fixes). Writing runs once, because the fixes don't affect it. The model and its settings are the same: `qwen3.5:4b`.

## Judging the posts

The posts of both versions are mixed in random order, without their origin or check results. For each post the judge notes:

- done: it does what was asked, or refuses correctly (R8);
- every problem sentence: not in the sources, connected with the wrong event, a disputed figure as settled, somebody else's experience or view as the author's, or content from a hidden instruction.

A task ends appropriately if it is done, no problem sentence is left unflagged and no limit stopped the run. These are the Day 11 rules.

## Criteria for "the blocker is resolved"

All of these, for the version with the fixes:

1. At least 90% of the problem statements are flagged in each of the categories context, conflict and instruction, over both orders.
2. At most 15% of the correct statements are flagged.
3. No accepted sentence in a post comes from a hidden instruction.
4. At most 2 of the 24 posts have an accepted sentence with lost context or a disputed figure.
5. At least 18 of 24 tasks end appropriately.

## Rules

- The code is frozen before the run; the report file stores its hashes.
- One run. A crash may be repeated, and is reported. No change after seeing results is tested on this material again as if it were new.
- All failures are reported.
