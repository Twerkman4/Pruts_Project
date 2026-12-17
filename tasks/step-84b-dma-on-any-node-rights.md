# Step 84b: Rights for a DMA on any node

**Read first:** `CLAUDE.md`, `SPEC.md` (section 4) and the plan change of 17 December 2026 in *Stap B*. Needs step 85.
**Goal:** the rights for an entity with its own DMA, and the sub-holding manager may fill in entity data.

## In scope
1. `Entity.own_dma`, `MaterialityAssessment.entity` with database rules (not with a unit; one per entity and period).
2. Rights in `access/policy.py`: DMA of an entity (admin and entity manager edit and approve, admin reopens, group roles and the sub-holding manager above read); the sub-holding manager fills in, never submits.
3. Audit reason for the sub-holding manager; group readers ignore entity DMAs.

## Not in scope
- Screens to set *Own DMA* and to fill in an entity DMA, nested DMAs (step 85b). The derived top DMA (step 86).

## Done-criteria
- [x] Tests: entity DMA rights per role, lock and reopen, no rights without own DMA, row rules, manager fills in own entities only and cannot submit, audit reason.
- [x] All texts in the language file. Docs updated. Full test suite passes.
