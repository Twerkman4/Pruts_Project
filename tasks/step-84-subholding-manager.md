# Step 84: Sub-holding manager role

**Read first:** `CLAUDE.md`, `SPEC.md` (section 4) and the plan *Stap B: DMA per sub-holding* (16 December 2026). Needs steps 82 and 83.
**Goal:** a user can be responsible for one sub-holding (a sub-consolidation with process *DMA scope*): read and comment on the data of its entities and own the DMA of that sub-holding.

## In scope
1. Role `subholding_manager` with `RoleAssignment.unit` (DMA scope of the same group only), assigned on the user screen, logged in the audit trail.
2. Rights in `access/policy.py` only: view unit, view entity data under the unit, review comments, view/edit/approve the DMA of the own unit. No data entry, no submit, no group pages, no group DMA, no reopen.
3. `MaterialityAssessment` can belong to a unit (data model only; the screens come in step 85).
4. A unit with managers cannot leave *DMA scope*.

## Not in scope
- DMA screens per sub-holding (step 85), the derived top DMA (step 86), data request per sub-holding (step 87).

## Done-criteria
- [x] Tests: role validation, audit entry, rights per action, entity isolation (other unit), group pages refused, approved lock and admin reopen, closed period, ended role.
- [x] All texts in the language file. Docs updated. Full test suite passes.
