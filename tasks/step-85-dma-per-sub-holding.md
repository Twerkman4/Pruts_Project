# Step 85: DMA per sub-holding

**Read first:** `CLAUDE.md`, `SPEC.md` (sections 4 and 5.2) and the plan *Stap B* (16 December 2026). Needs steps 82 to 84.
**Goal:** every DMA scope has its own DMA, with one shared pair of thresholds, and a sub-consolidation can follow the DMA of a DMA scope (DMA from).

## In scope
1. `ConsolidationUnit.dma_from`, with checks, audit and screens; `Entity.dma_node` follows it.
2. Start, fill in, approve, reopen and report per DMA scope (own pages under `dma/<group>/units/<unit>/`), rights as in step 84.
3. One pair of thresholds on the group page, copied to the sub-holding DMAs, locked while one is approved.
4. Group readers read the group row only; rollover copies all DMAs; menu link of a DMA scope opens its own DMA.

## Not in scope
- The derived group DMA (step 86), the data request per sub-holding (step 87), the menu and start page (step 88).

## Done-criteria
- [x] Tests: DMA from rules, start per scope, derived group row refused, manager rights and isolation, thresholds, applies-to limits, screens, rollover, code guard.
- [x] All texts in the language file. Docs updated. Full test suite passes.
