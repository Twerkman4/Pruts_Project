"""Questions and kinds that the group switches on with a start question in its disclosures (steps 27 and 27b). A choice
of the tool.

- S1_5 (non-employees, ESRS S1-6) and the kind 'non_employee' of S1_12, S1_13, S1_15 and S1_16 (S1-13) are only asked
  when the group says that non-employees in its own workforce are connected to material impacts, risks or opportunities
  (S1 AR 12).
- S1_8 (employees paid below the adequate wage benchmark, S1-9 paragraph 29) is only asked when the group says that
  not all employees are paid an adequate wage (S1 AR 18).
- E2_3 (substances of concern) and E2_4 (SVHC per hazard class) are only asked when the group says that it
  manufactures, formulates or imports substances (E2-5 paragraph 18); E2_5 (SVHC used) only when it says that it uses
  substances in production or services (paragraph 19). Step 30b.
- The kinds 'coal' and 'other_fossil_fuel' of E1_4 are only asked when the group says that it has operations in high
  climate impact sectors (E1 paragraph 27, E1-7_05 and E1-7_08). Step 58.

Until the group gives the answer that switches a question or kind on, entities do not see it, and it does not count for
completeness.

Step 60 (scoping): a question is also not asked when the group admin has left out every datapoint that the question
feeds because of a phase-in (esrs.scoping.question_excluded). Reporting the datapoints again shows the question again;
answers already given are kept, as with a start question."""

NON_EMPLOYEES = ("S1", "non_employees_material", True)
NOT_ALL_ADEQUATE = ("S1", "all_paid_adequate_wage", False)
MAKES_SUBSTANCES = ("E2", "makes_substances", True)
USES_SUBSTANCES = ("E2", "uses_substances", True)
HIGH_IMPACT = ("E1", "high_climate_impact", True)

# question key -> (topic, switch on the group's disclosure section of that topic, value that switches it on)
CONDITIONS = {"S1_5": NON_EMPLOYEES, "S1_8": NOT_ALL_ADEQUATE,
              "E2_3": MAKES_SUBSTANCES, "E2_4": MAKES_SUBSTANCES, "E2_5": USES_SUBSTANCES}
# part of a kind key -> the same; a kind with this part is only asked when the condition holds
KIND_CONDITIONS = {"non_employee": NON_EMPLOYEES, "coal": HIGH_IMPACT, "other_fossil_fuel": HIGH_IMPACT}


def _holds(condition, request) -> bool:
    from disclosures.models import DisclosureSection

    from core.request_cache import get_or_set

    topic, switch, value = condition
    # Read once per web request: a page asks this for every question and kind (load test, SPEC 8).
    section = get_or_set(("condition_section", request.period_id, topic),
                         lambda: DisclosureSection.objects.filter(period_id=request.period_id, topic_code=topic).first())
    return section is not None and getattr(section, switch) is value


def _excluded(question, request) -> bool:
    from core.request_cache import get_or_set
    from esrs.scoping import question_excluded
    from esrs.services import omitted_ids

    omitted = get_or_set(("omitted_ids", request.period_id), lambda: omitted_ids(request.period))
    return question_excluded(question.key, omitted)


def condition_met(question, request) -> bool:
    if _excluded(question, request):
        return False
    found = CONDITIONS.get(question.key)
    return found is None or _holds(found, request)


def kind_allowed(kind_key, request, _cache=None) -> bool:
    """False when a part of the kind is switched off by the group (KIND_CONDITIONS)."""
    from .kinds import parts

    for part in parts(kind_key):
        condition = KIND_CONDITIONS.get(part)
        if condition is not None and not _holds(condition, request):
            return False
    return True
