# Step 40: start a new period from the previous one

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.2, 5.3, 5.6, 6.2 and 5.11). Plan "Plan vergelijken met vorig jaar", approved by the owner on 12 December 2026 with all five proposals.
**Goal:** the group does not start every year from an empty page. Settings and texts of the group come over as a draft; numbers do not.

## In scope
1. `ReportingPeriod.started_from`: the period the new one was filled from (empty when not).
2. One service that copies, in one transaction, from the previous period (the period that ends last before the new one starts):
   - DMA: thresholds, scores, justification, IROs, entity-specific topics, "applies to". Status draft.
   - Per topic section: start questions, "no items" reasons, text, yes/no and year answers (no amounts and no counts), risk classifications, policies, actions, targets with their values, and the lists of the group (key materials, key products, pollutants, supplier categories, country regions, water stress marks, biodiversity locations). Status draft.
   - Group datapoint answers with text only (values are not copied).
   - Phase-in column and omitted datapoints.
   - Status of each scope 3 category, with reason.
3. Links between copied objects point to the copies (IROs, sub-topics, policies, actions).
4. A sub-topic or datapoint that is not in the standard version of the new period is skipped and reported.
5. Only the group admin; only once; only when the new period has no DMA, no sections, no group answers and no phase-in choices; not for a closed period.
6. Every copied record is in the audit trail with the source period.
7. A button on the periods page, with a note that the group admin checks the omitted phase-ins.

## Not in scope
- Numbers of entities, scope 3 amounts, amounts and counts in group answers, own biodiversity metrics.
- Evidence, comments, submissions, reviews, calculation runs and approvals.
- Starting the data request.

## Done-criteria
- [ ] Every period table is either copied or skipped on purpose (test that names each one).
- [ ] The copied DMA is a draft and gives the same material sub-topics as the source after approval.
- [ ] No number of the year is copied.
- [ ] Only the group admin can start it, only once, not for another group's period.
- [ ] All texts in the language file.
- [ ] Full test suite passes.
