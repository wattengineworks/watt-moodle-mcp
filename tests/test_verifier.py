import pytest

from watt_moodle_mcp.executor import execute_plan
from watt_moodle_mcp.plan import PlanError
from watt_moodle_mcp.planner import build_plan
from watt_moodle_mcp.verifier import verify_plan


def executed(source, moodle, config, workdir):
    plan = build_plan(source, moodle, config)
    execute_plan(plan, moodle, source=source, plans_dir=workdir.plans,
                 audit_log=workdir.audit_log, dry_run=False)
    return plan


def test_clean_run_verifies(source, moodle, config, workdir):
    plan = executed(source, moodle, config, workdir)
    result = verify_plan(plan, moodle, workdir)
    assert result.passed
    assert "VERIFIED: 32 of 32" in result.summary
    assert "3 rejected row(s) confirmed absent" in result.summary  # duplicate CRN not separately checked
    assert (workdir.processed / source.name).is_file() and not source.exists()
    report = (workdir.processed / f"{plan.plan_id}-report.md").read_text(encoding="utf-8")
    assert "Théâtre" in report


def test_deleted_course_fails_verify(source, moodle, config, workdir):
    plan = executed(source, moodle, config, workdir)
    victim = next(k for k, c in moodle.courses.items() if c["idnumber"] == "10101.202710")
    del moodle.courses[victim]
    result = verify_plan(plan, moodle, workdir)
    assert not result.passed and "missing in Moodle" in result.summary
    assert (workdir.failed / source.name).is_file()


def test_visible_course_flagged(source, moodle, config, workdir):
    plan = executed(source, moodle, config, workdir)
    next(iter(moodle.courses.values()))["visible"] = 1
    assert "expected hidden" in verify_plan(plan, moodle, workdir).summary


def test_must_run_first(source, moodle, config, workdir):
    plan = build_plan(source, moodle, config)
    with pytest.raises(PlanError, match="not been run"):
        verify_plan(plan, moodle, workdir)


def test_rerun_is_all_already_exists(source, moodle, config, workdir):
    first = executed(source, moodle, config, workdir)
    verify_plan(first, moodle, workdir)
    (workdir.inbox / source.name).write_bytes((workdir.processed / source.name).read_bytes())
    second = build_plan(workdir.inbox / source.name, moodle, config)
    assert second.count("already_exists") == 32 and second.count("ready") == 0


def test_verify_when_everything_already_exists_never_says_create(source, moodle, config, workdir):
    first = executed(source, moodle, config, workdir)
    verify_plan(first, moodle, workdir)
    (workdir.inbox / source.name).write_bytes((workdir.processed / source.name).read_bytes())
    second = build_plan(workdir.inbox / source.name, moodle, config)
    result = verify_plan(second, moodle, workdir)
    assert result.passed and "VERIFIED: 32 of 32" in result.summary
    assert "create_term_shells" not in result.summary


def test_verify_plan_with_nothing_usable_does_not_mention_create(tmp_path, moodle, config, workdir):
    bad = workdir.inbox / "all_bad.csv"
    header = ("term_code,crn,subject,course_number,section,course_code,title,"
              "instructor_username,instructor_email,start_date,end_date,department\n")
    bad.write_text(header + "202710,1,BIOL,1010,A01,BIOL-1010-A01,T,,,2027-01-11,2027-04-23,BIOL\n",
                   encoding="utf-8")
    plan = build_plan(bad, moodle, config)
    with pytest.raises(PlanError) as e:
        verify_plan(plan, moodle, workdir)
    assert "create_term_shells" not in str(e.value)
