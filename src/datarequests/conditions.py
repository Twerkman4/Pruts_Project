"""Questions that the group switches on with a start question in its disclosures (step 27). A choice of the tool.

S1_5 (non-employees, ESRS S1-6) is only asked when the group says that non-employees in its own workforce are
connected to material impacts, risks or opportunities (S1 AR 12). Until the group answers yes, entities do not see the
question, and it does not count for completeness."""

# question key -> (topic, switch on the group's disclosure section of that topic)
CONDITIONS = {"S1_5": ("S1", "non_employees_material")}


def condition_met(question, request) -> bool:
    found = CONDITIONS.get(question.key)
    if found is None:
        return True
    from disclosures.models import DisclosureSection

    topic, switch = found
    section = DisclosureSection.objects.filter(period_id=request.period_id, topic_code=topic).first()
    return section is not None and getattr(section, switch) is True
