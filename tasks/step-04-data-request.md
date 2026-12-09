# Step 04: data request linked to the DMA

**Read first:** `CLAUDE.md` and `SPEC.md` (especially sections 4, 5.2 and 5.3).
**Goal:** the group asks entities for data. The approved DMA decides which questions each entity gets.

Plan approved by the owner on 9 December 2026 (document "Step 04: data-uitvraag gekoppeld aan DMA").

## In scope
1. **Question catalogue** loaded from `reference/question-catalogue-v1.json` (10 questions). Read-only after release.
2. **Sites** per entity: name, type, country, NACE code. Entity data, so the normal entity rules and lock apply.
3. **Data request** per group per period. Only the group admin starts it, and only after the DMA is approved. Stores the material sub-topics at start and a deadline.
4. **Which questions:** a question is required when it is always required or at least one linked sub-topic is material.
5. **Update** after the DMA was reopened and approved again: new questions are added; questions no longer needed stay with their answers and are marked.
6. **Answers:** exact decimal value with a fixed unit (or text for NACE), per entity or per site, per kind where the question has kinds. Labels: measured, estimated (reason required), not applicable (reason required).
7. **Evidence:** attachment per answer; required where the question says so, except for not applicable.
8. **Submit:** the entity manager can only submit when every required question is answered and evidence is complete.
9. **Progress** per entity for the group.
10. Remove the step 02 placeholder `EntityNote`.

## Out of scope
- Calculations (MWh, CO2e), emission factors, ledger upload.
- Email reminders.
- Group-level data (ledger, revenue, HR).

## Done-criteria
- [x] Spec v0.6 with section 5.3.
- [x] Catalogue loads exactly 10 questions; released catalogue cannot change.
- [x] Hand-made cases: which questions an entity gets for different DMA outcomes.
- [x] No data request without an approved DMA; only the group admin starts and updates it.
- [x] Entity isolation and role rights on every new endpoint (403).
- [x] No submit with open questions or missing required evidence.
- [x] Estimated and not applicable need a reason; values are exact decimals.
- [x] Update after a reopened DMA removes nothing.
- [x] Every change in the audit trail; all texts in the language file; full test suite passes.
