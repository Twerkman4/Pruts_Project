# Step 08: E1 reporting by the group

**Read first:** `CLAUDE.md` and `SPEC.md` (especially sections 4, 5.2, 5.4 and 5.5).
**Goal:** the group admin fills in, approves and locks the E1 disclosures E1-1 to E1-6 for a reporting period.

Plan approved by the owner on 10 December 2026 (document "Step 08: E1-verslaglegging", including the answers to the five open questions: E1-2 and E1-3 included; first reporting year 2027, phase-in shown as information; intensity denominator entered by the group; no reviewer comments on E1 texts; no baseline yet, so the tool can take it from the approved figures).

## In scope
1. Reference file `reference/esrs-e1-gdr-2026-1563.json`: paragraph texts copied from the official regulation; datapoint IDs, data types and phase-ins from the EFRAG draft datapoint list. Build script in `reference/tools/`.
2. Start questions (transition plan, fossil fuel CapEx, scenario analysis) that decide which datapoints apply.
3. Text, amount, year and yes/no answers for E1-1, E1-2 and E1-3, or "not applicable" with a reason. Physical or transition classification for each material climate-related risk from the DMA.
4. Policies (E1-4, GDR-P), actions (E1-5, GDR-A, par. 22) and targets (E1-6, GDR-T, par. 24) linked to E1 sub-topics and IROs of the approved DMA. Explanation when there are none (ESRS 2 par. 39 and 52).
5. Target values (baseline, milestones, target). Progress of absolute GHG targets from the approved run, calculated with exact decimals. Baseline from approved figures with one button.
6. Approval by the group admin with a completeness check; full content and reference hash stored; locked until reopened with a reason.

## Out of scope
- E1-7 to E1-11, AI draft text, export, reviewer comments on E1 texts, extra questions for entities.

## Done-criteria
- [x] SPEC v0.10 with section 5.5 and glossary terms.
- [x] Every datapoint the tool asks exists in the reference file, with its paragraph; no invented text.
- [x] Only the group admin edits, approves and reopens; reviewer and auditor read; entity users and other tenants get 403 on every screen.
- [x] E1 must be material in the approved DMA; a reopened DMA blocks editing and approval.
- [x] Rules for actions and targets (lever, ranges, scopes, shares add up to 100, coverage, unit and denominator).
- [x] Progress matches the hand-calculated values in `tests/fixtures/step08_e1.json`.
- [x] Approval locks everything; reopen only with a reason; every change in the audit trail with old and new value.
- [x] All texts English in the language file; full test suite passes.
