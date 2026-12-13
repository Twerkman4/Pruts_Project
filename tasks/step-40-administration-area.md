# Step 40: administration area

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 4 and 8). Plan approved by the owner on 12 December 2026.
**Goal:** one place where the group admin sets up the group, in four blocks: Dimensions, Security, Application settings, Metadata.

## In scope
1. Start page and its own left menu, opened from *Administration* in the top bar. The reporting menu has one link to it.
2. Dimensions: entities, consolidation structure, reporting periods (existing) and a read-only page with the fixed dimensions, the scenario and UD1 to UD8.
3. Security: users and audit log (existing) and a read-only page with the roles of SPEC section 4.
4. Application settings: group settings (name, country, reporting currency, consolidation approach), changeable by the group admin until a period is approved, logged. Links to the phase-in column and the DMA thresholds.
5. Metadata: read-only question catalogue (versions and questions), ESRS datapoints per topic, links to the lists of the group.

## Not in scope
- Editing questions, datapoints, dimensions or roles on screen.
- Moving existing screens or changing rights of existing actions.

## Done-criteria
- [x] Only the group admin opens the area; the auditor sees only the audit log (test per role).
- [x] The area has its own menu in four blocks; the reporting menu has one link to it.
- [x] Group settings change is logged with old and new value, and is refused after an approved period and for every other role.
- [x] All texts in the language file.
- [x] Full test suite passes.
