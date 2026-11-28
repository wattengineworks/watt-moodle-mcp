from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from watt_moodle_mcp.plan import load_plan, save_plan
from watt_moodle_mcp.planner import build_plan, summarize_plan


def test_plan_from_fixture(source, moodle, config, workdir):
    plan = build_plan(source, moodle, config, now=datetime(2026, 11, 28, tzinfo=timezone.utc))
    assert plan.plan_id.startswith("20261128-000000-")
    assert plan.term_name == "Winter 2027" and plan.site_name == "Fake Moodle"
    assert plan.count("ready") == 32 and len(plan.rejected) == 4
    assert plan.categories[0].idnumber == "202710" and plan.categories[0].parent_idnumber is None
    biol = plan.category("202710.BIOL")
    assert (biol.name, biol.parent_idnumber, biol.status) == ("Biology", "202710", "to_create")
    assert plan.category("202710.CHEM").name == "CHEM"  # no name configured -> code
    first = plan.courses[0]
    assert first.category_idnumber == "202710.BIOL"
    # midnight local time on the start date, using the tz database (not a hard-coded offset)
    assert first.startdate == int(datetime(2027, 1, 11, tzinfo=ZoneInfo("America/Winnipeg")).timestamp())
    assert moodle.count_calls("core_course_create_courses") == 0  # planning never writes


def test_existing_things_detected(source, moodle, config):
    moodle.categories[5] = {"id": 5, "name": "Winter 2027", "idnumber": "202710", "parent": 0}
    moodle.courses[9] = {"id": 9, "idnumber": "10101.202710", "shortname": "10101.202710"}
    plan = build_plan(source, moodle, config)
    assert plan.category("202710").status == "exists" and plan.category("202710").moodle_id == 5
    assert plan.count("already_exists") == 1 and plan.count("ready") == 31


def test_save_load_roundtrip_and_summary(source, moodle, config, workdir):
    plan = build_plan(source, moodle, config)
    save_plan(plan, workdir.plans)
    again = load_plan(plan.plan_id, workdir.plans)
    assert again == plan
    text = summarize_plan(plan)
    assert "32 course(s) ready" in text and "4 row(s) rejected" in text
    assert "line 37" in text and "preview_term_shells" in text
