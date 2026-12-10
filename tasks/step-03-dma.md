# Step 03: double materiality assessment (DMA)

**Read first:** `CLAUDE.md` and `SPEC.md` (especially section 5.2).
**Goal:** the group records its double materiality assessment per reporting period, based on ESRS 1 Appendix A. The tool calculates which topics are material. After approval, the DMA is locked.

Plan approved by the owner on 9 December 2026 (document "Step 03: DMA-module (plan en spec-voorstel)").

## In scope

1. **Topic catalogue** loaded from `reference/esrs1-appendix-a-2026-1563.json`: 10 topics, 37 sub-topics. Versioned; read-only after release.
2. **Assessment per group per period**: thresholds for impact and financial materiality (1-5, default 3), status draft or approved.
3. **Sub-topic assessment**: impact score (1-5), financial score (1-5), justification (required). Material = at least one score >= its threshold. Calculated, never typed.
4. **Entity-specific topics** (ESRS 1 para. 11): name and description; assessed like a sub-topic.
5. **IROs** per assessed sub-topic: description, type, actual/potential and positive/negative (impacts only), value chain location, time horizon. No own score.
6. **Evidence**: existing `Attachment` model, linked to the assessment.
7. **Approval and reopen**: only the group admin. Approval stores the score descriptions used. Reopen needs a reason.
8. **Rights** in `access/policy.py`: group admin edits; group admin, reviewer and auditor read; entity roles and other tenants are refused.
9. **Screens**: overview, assess sub-topic (with IROs), thresholds, result (list + matrix), approve and reopen.
10. **Audit trail** for every change, with old and new value.

## Out of scope
- ESRS 2 disclosures (IRO-1, IRO-2, SBM-3 text), policies, actions, targets.
- Linking the DMA result to data questions (next step).
- Import of an existing DMA from Excel.

## Done-criteria
- [ ] Spec v0.5 with section 5.2.
- [ ] Catalogue loads exactly 10 topics and 37 sub-topics; a released catalogue cannot change.
- [ ] Permissions matrix for all DMA actions and roles; refusals (403) for entity roles and other tenants on every DMA endpoint.
- [ ] Materiality calculated from scores and thresholds, tested with hand-made cases at and around the threshold.
- [ ] Scores outside 1-5 and empty justifications are refused.
- [ ] After approval nobody can change the DMA; reopen only with reason, logged.
- [ ] Every change logged with old and new value.
- [ ] All texts in the language file; full test suite passes.
