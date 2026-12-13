# Step 43: ESRS 2 basis (BP-1, GOV-1 to GOV-4, IRO-1, IRO-2)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.6, 5.9 and 5.12). Plan approved by the owner on 13 December 2026 (review points 3 and 4, with the three proposals).
**Goal:** the group fills in the general disclosures that every undertaking must report, and the tool fills in what it already knows.

## In scope
1. A group page for ESRS 2 like S2: every datapoint of BP-1, GOV-1 to GOV-4, IRO-1 and IRO-2 from the official catalogue. Start, lock, approve and reopen by the group admin; audit trail for every change.
2. ESRS 2 always applies: the page starts once the DMA is approved, with no materiality condition. No policies, actions or targets.
3. Derived by the tool, never typed: BP-1_01, BP-1_04, BP-1_05, IRO-1_06, IRO-2_01, IRO-2_02, IRO-2_05. Shown on the page and stored in the approval record.
4. GOV-1_01, GOV-1_03 and GOV-2_04 as a percentage (0 to 100). IRO-2_03 only when E1 is not material. Conditional datapoints are optional.
5. Menu link under General disclosures (ESRS 2). The BP-2 overview shows these datapoints as in the tool.

## Not in scope
- SBM-1 to SBM-3 (SPEC section 9).
- Text written by the tool or by AI.

## Done-criteria
- [ ] Every datapoint of the six DRs is asked or derived; derived values match a hand check.
- [ ] Only the group admin edits and approves; reviewer and auditor read; entity users get nothing (server side).
- [ ] Approval needs the required datapoints and stores the derived values.
- [ ] All texts in the language file. Full test suite passes.
