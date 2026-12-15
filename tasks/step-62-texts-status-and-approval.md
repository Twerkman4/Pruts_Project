# Step 62: official texts, status per requirement, read view, validation before Approve (review cluster C)

**Read first:** `CLAUDE.md`, `SPEC.md` 5.12 and 8. Plan approved by the owner on 15 December 2026 (review points 4, 5, 6 and 7).
**Model:** Opus for the approval rule (it changes what blocks approval); Sonnet would do for the screens.

## In scope
1. Official ESRS texts (every page that shows them, through `disclosures/paragraphs.html`): points (a), (b) and
   sub-points i., ii. on their own lines (`core/legal_text.py`, filter `legal`). Layout only: no word changes.
2. Topic overview: a Status column per disclosure requirement (Not started, Draft, Complete, Approved). Derived from
   the open points and the saved answers; nothing new is stored.
3. Approved section (or a reader without edit rights): a document-like view of the answers.
4. Validation before Approve: the open points show before the click, with the datapoint name; the Approve button is
   off while the list is not empty; the server keeps the same check. New ESRS 2 start question
   `has_sustainability_incentives` (paragraph 14) that makes GOV-2_01 to GOV-2_04 required when the answer is yes.

## Done-criteria
- [x] Tests: `tests/test_step62_texts_status_approval.py`; `tests/test_step51_ux.py` and `tests/test_esrs2_basis.py` follow the new rule.
- [x] Migration `disclosures/0018_step62_incentives` (one nullable field; safe on existing data: an open start question).
- [x] Texts in `src/locale/en.json`; SPEC v0.68.

## Still open
- An ESRS 2 section approved before this step stays approved. After a reopen the start question must be answered.
