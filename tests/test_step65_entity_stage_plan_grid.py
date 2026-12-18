"""Step 65: the entity sidebar as a stage plan and the compact input grid (tabs per location, accordion groups)."""

from django.urls import reverse

from datarequests import grid, groups

from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)
from tests.test_grid import _url


def _nav(page):
    return page.split('class="sidenav"')[1].split("</nav>")[0]


def test_sidebar_numbers_the_stages_in_esrs_order_without_duplicates(fx, answered, client_for):  # noqa: F811
    entity = fx.entities["A"]
    page = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[entity.id, "E1"])).content.decode()
    nav = _nav(page)
    assert nav.index("Overview") < nav.index("Profile and sites") < nav.index("Energy and direct emissions")
    assert nav.index("Energy and direct emissions") < nav.index("Scope 3 amounts") < nav.index("Review")
    for label in ["Profile and sites", "Energy and direct emissions", "Scope 3 amounts", "Review"]:
        assert nav.count(label) == 1, label
    assert "Fill in (E1)" not in nav and 'class="steps"' not in page


def test_sidebar_marks_the_profile_as_the_start_while_it_is_open(fx, client_for, request_):
    entity = fx.entities["A"]
    page = client_for(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[entity.id])).content.decode()
    assert "Start here" in _nav(page)


def test_sidebar_has_one_entrance_per_theme_with_results(fx, client_for, request_):
    from datarequests import services as dr
    # the fixture entity A gets E5 and S1 questions through the catalogue when the group scope includes them
    entity = fx.entities["A"]
    page = client_for(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[entity.id])).content.decode()
    nav = _nav(page)
    themes = grid.topics_for(request_, entity)
    assert themes[0] == grid.PROFILE_TOPIC
    assert nav.count("Key materials and waste") == (1 if "E5" in themes else 0)
    assert nav.count("Workforce metrics") == (1 if "S1" in themes else 0)
    assert dr is not None


def test_theme_grid_has_no_profile_block_and_no_for_or_unit_column(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    head = page.split("<thead>")[1].split("</thead>")[0]
    for column in ["Data ID", "Question", "Value", "Data quality", "Check"]:  # step 68; step 71 moved source down
        assert f">{column}<" in head, column
    assert ">Source<" not in head and ">Evidence<" not in head
    assert ">For<" not in head
    assert ">Unit<" in head  # step 75: the unit has its own column again, never inside the value cell
    assert "NACE code of the site" not in page
    assert 'class="unit-cell"' in page  # step 75: the unit sits in its own column next to the value


def test_theme_grid_groups_questions_in_accordions_with_progress(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert "Electricity and guarantees of origin" in page and "Natural gas and stationary fuels" in page
    assert "data-group-toggle" in page and " done<" in page


def test_theme_grid_has_a_tab_per_location_and_the_whole_entity(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert "data-tabs" in page and 'data-tab-for="tab-0"' in page and "Plant A1" in page


def test_site_theme_without_sites_shows_one_empty_state(fx, client_for, request_):
    from datarequests import services as dr

    entity = fx.entities["A"]
    themes = grid.topics_for(request_, entity)
    theme = next((t for t in themes if t == "E3"), None)
    if theme is None:  # the fixture request has no water questions: the E1 grid with no sites shows the same state
        theme = "E1"
    page = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[entity.id, theme])).content.decode()
    assert page.count("Go to Step 1: Add sites") == 1
    assert "Add a site first" not in page
    assert dr is not None


def test_e1_tool_groups_have_labels_and_other_themes_use_the_official_dr_titles():
    from types import SimpleNamespace

    from core.texts import t

    for name, _ in groups.GROUPS["E1"]:
        assert not t(f"grid.group.E1.{name}").startswith("grid.group."), name
    assert groups.dr_title("S1-9") == "Adequate wages" and groups.dr_title("S1-10") == "Social protection"
    assert groups.dr_title("E5-4") == "Resource inflows" and groups.dr_title("E5-5") == "Resource outflows"
    question = SimpleNamespace(key="S1_8", esrs_references=["S1-9"])
    assert groups.group_of("S1", question) == "S1-9"
    assert groups.group_order("S1", "S1-5") < groups.group_order("S1", "S1-13")  # numeric, not alphabetical


def test_rows_stay_in_group_order_inside_a_location(fx, answered):  # noqa: F811
    (section,) = grid.build(answered, fx.entities["A"], "E1")
    for tab in section.tabs:
        order = [groups.group_order("E1", g.name) for g in tab.groups]
        assert order == sorted(order)
        assert sum(len(g.rows) for g in tab.groups) == len([r for r in section.rows if (r.site.id if r.site else 0) == tab.id])


def test_entity_isolation_still_holds_for_the_grid(fx, client_for, answered):  # noqa: F811
    other = fx.entities["B"]
    r = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[other.id, "E1"]))
    assert r.status_code in (403, 404)

