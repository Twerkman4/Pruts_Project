"""Step 70: Save also calculates. The grid shows MWh and t CO2e per E1 row and the summary of S1 and E5, all from the
saved answers; there is no separate Calculate button and nothing is stored. Values are the hand calculation of
tests/fixtures/step05_emissions.json."""

from django.urls import reverse

from calculations.models import CalculationRun
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)
from tests.test_grid import _url


def test_no_separate_calculate_button(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert 'value="calculate"' not in page and "?calculate=1" not in page


def test_e1_grid_shows_mwh_and_tonnes_per_row_without_a_click(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert ">MWh<" in page and ">t CO2e<" in page
    assert '<td class="num calc">412,35</td>' in page  # 412,350 kWh / 1,000 = 412.35 MWh (step 72: two decimals)
    assert "82,47<" in page  # 412,350 kWh x 0.2 kg CO2e/kWh = 82.47 t (location-based, two decimals)
    assert "80,566" in page and "106,068" in page and "70,299" in page  # entity totals, hand calculation
    assert not CalculationRun.objects.exists()  # shown, not stored


def test_save_redirects_to_the_grid_with_new_values(fx, client_for, answered):  # noqa: F811
    response = client_for(fx.users["user_a"]).post(_url(fx), {"action": "save"})
    assert response.status_code == 302 and response["Location"] == _url(fx)


def test_old_calculate_action_still_saves(fx, client_for, answered):  # noqa: F811
    response = client_for(fx.users["user_a"]).post(_url(fx), {"action": "calculate"})
    assert response.status_code == 302


def test_other_entity_sees_no_calculation(fx, client_for, answered):  # noqa: F811
    response = client_for(fx.users["user_b"]).get(reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"]))
    assert response.status_code in (403, 404)


def test_e5_grid_shows_the_waste_summary_of_the_saved_values(fx, client_for):
    from tests import test_waste

    group, period = fx.groups["northwind"], fx.periods[("northwind", "fy2026")]
    test_waste.approved_dma(fx, period, ("E1.1", "E5.3"))
    request = test_waste.dr.start_request(fx.users["admin"], group, period, test_waste.DEADLINE)
    users = {"A": fx.users["user_a"], "B": fx.users["user_b"]}
    for a in test_waste.FIXTURE["answers"]:
        rq = request.requested_questions.get(question__key=a["q"])
        test_waste.dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq, kind=a.get("kind", ""),
                                  value=a["value"], text=a.get("text", ""))
    page = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[fx.entities["A"].id, "E5"])).content.decode()
    calculated = page.split('id="calculated"')[1].split("</section>")[0]
    assert "Calculated from the saved values" in page
    # hand calculation in tests/fixtures/step24_waste.json: entity A 92.5 t in total, 3.2 % destination unknown
    assert "92,5" in calculated and "3,2 %" in calculated
