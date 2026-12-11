# Step 23: water (ESRS E3)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.3, 5.6 and 5.8). First topic of the plan "Plan E2 tot en met E5" (approved by the owner on 10 December 2026, with the proposals for the open questions). Builds on steps 21 and 22.
**Goal:** entities give their water per site in the E3 grid; the group marks sites in areas with water stress and fills in E3-1 to E3-3; the tool calculates the E3-4 water metrics.

## In scope
1. Question catalogue v4: E3_1 water withdrawn (evidence required), E3_2 discharged, E3_3 recycled and reused, E3_4 stored; per site, in m³ (E3 AR 5), linked to sub-topic E3.1. Only asked when E3.1 is material and applies to the entity. Empty is not delivered; 0 must be entered.
2. Water stress: the group admin marks every active site as in an area with water stress or not, with a basis (AR 2 indicators as help text). The tool has no map data. Every site must be marked before E3 can be approved.
3. Calculation (deterministic, exact decimals, not stored): consumption = withdrawal - discharge per site (AR 4). A site with discharge above withdrawal, or without one of both, gets no consumption and is listed. Consumption in water stress = consumption of marked sites. Totals per entity, sub-consolidation and group (100% per subsidiary).
4. Group: E3-1_01 as yes/no; E3-2_01 as a mark per action (water only); policies, actions and targets as in step 22.
5. Facts and export: E3-4_03 to E3-4_06 from the answers, E3-4_01 and E3-4_02 calculated per site.
6. Screens: grid "Fill in (E3)", "Water metrics (E3-4)" for the group and per entity, "Sites in areas with water stress" under the E3 disclosures. Menu links only when E3 is material.

## Not in scope
- Submitting each topic on its own (open question 4 of the plan): needs a change to locking and review (SPEC 5.3, 5.4). Water questions are part of the entity's data request submission until then.
- Measuring consumption directly (owner: always calculate).

## Done-criteria
- [x] The fixture `tests/fixtures/step23_water.json` gives exactly the hand-calculated totals per entity and for the group.
- [x] Marks need a basis, are logged and only the group admin sets them; E3 cannot be approved with unmarked sites.
- [x] Entity users see only their own water (pages and facts); they cannot see the group page or the marks.
- [x] All texts in the language file.
- [x] Full test suite passes.
