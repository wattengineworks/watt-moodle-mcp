import json

import pytest

from watt_moodle_mcp.executor import execute_plan
from watt_moodle_mcp.plan import PlanError, load_plan, save_plan
from watt_moodle_mcp.planner import build_plan


def run(plan, moodle, workdir, source, **kw):
    return execute_plan(plan, moodle, source=source, plans_dir=workdir.plans,
                        audit_log=workdir.audit_log, **kw)


@pytest.fixture
def plan(source, moodle, config, workdir):
    p = build_plan(source, moodle, config)
    save_plan(p, workdir.plans)
    return p


def test_dry_run_changes_nothing(plan, moodle, workdir, source):
    text = run(plan, moodle, workdir, source)
    assert "DRY RUN" in text and "32 hidden course(s)" in text
    assert moodle.count_calls("core_course_create_courses") == 0
    assert not workdir.audit_log.exists()
    assert load_plan(plan.plan_id, workdir.plans).status == "planned"


def test_real_run_creates_categories_then_courses(plan, moodle, workdir, source):
    text = run(plan, moodle, workdir, source, dry_run=False, batch_size=10)
    assert "32 course(s) created" in text
    assert len(moodle.courses) == 32
    assert moodle.count_calls("core_course_create_courses") == 4  # 10+10+10+2
    term = next(c for c in moodle.categories.values() if c["idnumber"] == "202710")
    biol = next(c for c in moodle.categories.values() if c["idnumber"] == "202710.BIOL")
    assert term["parent"] == 0 and biol["parent"] == term["id"] and biol["name"] == "Biology"
    course = next(c for c in moodle.courses.values() if c["idnumber"] == "10101.202710")
    assert course["visible"] == 0 and course["categoryid"] == biol["id"]
    saved = load_plan(plan.plan_id, workdir.plans)
    assert saved.status == "executed" and saved.count("created") == 32
    lines = [json.loads(l) for l in workdir.audit_log.read_text(encoding="utf-8").splitlines()]
    assert all(l["result"] == "ok" for l in lines)


def test_cannot_run_twice(plan, moodle, workdir, source):
    run(plan, moodle, workdir, source, dry_run=False)
    with pytest.raises(PlanError, match="already been run"):
        run(load_plan(plan.plan_id, workdir.plans), moodle, workdir, source, dry_run=False)


def test_changed_source_refused(plan, moodle, workdir, source):
    source.write_text(source.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(PlanError, match="has changed"):
        run(plan, moodle, workdir, source, dry_run=False)


def test_batch_failure_falls_back_to_single(plan, moodle, workdir, source):
    moodle.fail_next_batch_create = True
    moodle.reject_shortnames = {"10101.202710"}
    text = run(plan, moodle, workdir, source, dry_run=False)
    assert "31 course(s) created" in text and "1 failed" in text and "shortnametaken" in text
    assert len(moodle.courses) == 31


def test_crash_then_resume(plan, moodle, workdir, source):
    moodle.crash_after_creates = 1
    with pytest.raises(RuntimeError):
        run(plan, moodle, workdir, source, dry_run=False)
    partial = load_plan(plan.plan_id, workdir.plans)
    assert partial.status == "executing" and partial.count("created") == 10
    moodle.crash_after_creates = None
    text = run(partial, moodle, workdir, source, dry_run=False)
    assert "32 course(s) created" in text  # cumulative across both runs
    assert len(moodle.courses) == 32  # nothing created twice
