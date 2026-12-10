# Step 12: ESRS datapoint catalogue and phase-in switch

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.6).
**Goal:** the tool knows every ESRS datapoint, shows what it covers, and lets the group admin leave out datapoints with a phase-in.

Owner decision of 10 December 2026: cover E1 fully, then E2–E5, S1–S4 and G1; phase-in parts can be switched off by the admin only.

## In scope
1. SPEC v0.15 (5.6).
2. Reference file with all 359 datapoints and their official paragraph text, built by a script.
3. Overview per topic and disclosure requirement: where the tool asks for each datapoint, phase-in per column.
4. Group admin leaves out or reports again a datapoint with a phase-in, with reason; audit trail; locked after approval.
5. A left-out datapoint does not block the approval of the E1 disclosures and is stored in the approval record.

## Out of scope
- New questions for E1-6 target values, E1-7 to E1-11, E2–G1 (next steps).

## Done-criteria
- [x] Every datapoint has official paragraph text; E1 texts equal the hand-checked file.
- [x] Only the group admin can switch; other roles, entity users and other tenants get 403.
- [x] Reason required; only datapoints with a phase-in; every change in the audit trail; nothing deleted.
- [x] No change after approval of the topic.
- [x] All texts English in the language file; full test suite passes.
