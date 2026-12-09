# Step 07: review and approval

**Read first:** `CLAUDE.md` and `SPEC.md` (especially sections 4, 5 and 5.4).
**Goal:** the group checks each entity's submitted data with comments, marks it as reviewed, and two group admins approve the period's figures.

Plan approved by the owner on 9 December 2026 (document "Step 07: review en goedkeuring", including the answers to the five open questions).

## In scope
1. Comments by the group reviewer and group admin on an answer, a scope 3 amount, a result line or the entity as a whole. Replies by the entity manager and entity user. Close and reopen by reviewer or admin. Written once (database trigger).
2. Review status per entity: the group admin marks "reviewed" when both parts are submitted and no comment is open. Reopening sets it back.
3. Period approval by two different group admins (managing director and finance manager) for one calculation run, with the totals stored. Withdraw with a reason.
4. While an approval exists: no reopen, no change of review status, no change of scope 3 category status.
5. Screens: review page per entity, review and approval page for the group, comment counts next to answers, scope 3 amounts and result lines, approved run marked on the emission screens.

## Out of scope
- Email notifications, AI flags for unusual values, comments on the DMA, export.

## Done-criteria
- [x] Spec v0.9 with section 5.4; section 9 matches v0.8.
- [x] Only reviewer and admin comment and close; the entity's own people reply; the auditor only reads (403 otherwise).
- [x] Entity isolation on every new screen (403); comments of another entity never show.
- [x] Comments, replies, status changes and signatures cannot change (database trigger); every change in the audit trail.
- [x] Reviewed only after both submissions and with no open comments; reopening sets it back.
- [x] Approval only when all entities are reviewed, no comment is open and the run is newer than the last submission; two different people in the two roles; same run for both.
- [x] Approved totals match the hand-calculated values of steps 05 and 06.
- [x] Locked until withdrawn with a reason; all texts English in the language file; full test suite passes.
