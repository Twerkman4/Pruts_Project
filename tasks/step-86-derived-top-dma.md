# Step 86: The derived DMA of the top

**Read first:** `CLAUDE.md`, `SPEC.md` (section 5.2) and the plan *Stap B* (step 86, updated 17 December 2026). Needs steps 84b, 85 and 85b.
**Goal:** the group admin approves the DMA of the top; it is calculated from all approved DMAs of the parts.

## In scope
1. Derivation on approval: highest scores, shared thresholds, applies to per entity, entity-specific topics, links to the parts.
2. Approval only when every needed part is approved; reopening a part ends the approval of the top, with an audit entry.
3. IROs of the parts for ESRS 2, disclosures, report, Excel, Word and statement (`iros_of`).
4. Group page with scores per DMA, the waiting list and the approve and reopen buttons; `Covers the entities of` in the report.

## Not in scope
- The data request per DMA (step 87), the menu and start pages (step 88).

## Done-criteria
- [x] Tests: blocked until all parts are approved, highest scores, applies to, IROs stay with the parts, expiry and rebuild, no hand input, rights, readers, page, statement line.
- [x] All texts in the language file. Docs updated. Full test suite passes.
