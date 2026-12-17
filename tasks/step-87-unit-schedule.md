# Step 87: dates per sub-consolidation in the data request

SPEC 5.3 (v0.89). Owner choice 17 Dec 2026: an open-on date and a deadline per sub-consolidation, without a lock.

## What
- One data request per period stays. The questions per entity already follow the derived top DMA (step 86).
- New model `UnitSchedule` (request, unit, opens_on, deadline). Empty dates = no own schedule.
- An entity gets the nearest schedule above it, per date. No schedule: the deadline of the request, no open-on date.
- Only the group admin sets dates (`Action.MANAGE_DATA_REQUEST`). Changes go to the audit trail (object = the unit).
- The open-on date is shown on the entity page. It does not lock anything.
- The group page has one form with a date pair per sub-consolidation (`opens-<id>`, `deadline-<id>`).

## Done when
- Services, view, template and language keys are in place; tests in `tests/test_step87_unit_schedule.py` pass.
- The full suite passes.

## Open
- Step 88: menu and start page.
