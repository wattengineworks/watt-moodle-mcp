"""Independently re-read Moodle, write the run report, file the source CSV."""

from __future__ import annotations

import csv
import io
import shutil
from dataclasses import dataclass

from .moodle_client import MoodleAPI
from .plan import Plan, PlanError
from .planner import find_course_by, find_courses_by_idnumber
from .workdir import Workdir


@dataclass
class VerifyResult:
    passed: bool
    summary: str


def _check_course(plan: Plan, c, found: dict | None) -> str:
    if not found:
        return "missing in Moodle"
    expected_cat = plan.category(c.category_idnumber).moodle_id
    problems = []
    if found.get("shortname") != c.shortname:
        problems.append(f"shortname is {found.get('shortname')}")
    if int(found.get("visible", 1)) != 0:
        problems.append("course is visible (expected hidden)")
    if int(found.get("categoryid", -1)) != expected_cat:
        problems.append(f"category id is {found.get('categoryid')} (expected {expected_cat})")
    if int(found.get("startdate", 0)) != c.startdate or int(found.get("enddate", 0)) != c.enddate:
        problems.append("start/end dates differ from the plan")
    return "; ".join(problems)


def verify_plan(plan: Plan, moodle: MoodleAPI, workdir: Workdir) -> VerifyResult:
    if plan.status != "executed" and plan.count("ready") == 0:
        if plan.count("already_exists") == 0:
            raise PlanError(f"Plan {plan.plan_id} has no courses to create or check. "
                            "Nothing more to do for this file.")
        # Everything already exists in Moodle: nothing to create, so just check it.
    elif plan.status != "executed":
        raise PlanError(f"Plan {plan.plan_id} has not been run yet. Call create_term_shells "
                        "first (after the user approves the preview).")

    rows: list[tuple[str, str, str, str]] = []  # (outcome, shortname/crn, course_code, detail)
    ok = bad = 0
    found = find_courses_by_idnumber(moodle, [c.idnumber for c in plan.courses])
    for c, hit in zip(plan.courses, found):
        problem = _check_course(plan, c, hit)
        if problem:
            bad += 1
            rows.append(("PROBLEM", c.shortname, c.course_code, problem))
        else:
            ok += 1
            rows.append(("OK", c.shortname, c.course_code, f"{c.status.replace('_', ' ')}: {c.fullname}"))

    planned_ids = {c.idnumber for c in plan.courses}
    absent_ok = 0
    for r in plan.rejected:
        idnumber = f"{r.crn}.{plan.term_code}" if r.crn else ""
        if not idnumber or idnumber in planned_ids:
            rows.append(("REJECTED", r.crn or "?", r.course_code, f"{r.reason} (absence not separately checked)"))
            continue
        if find_course_by(moodle, "idnumber", idnumber):
            bad += 1
            rows.append(("PROBLEM", idnumber, r.course_code, f"rejected row exists in Moodle ({r.reason})"))
        else:
            absent_ok += 1
            rows.append(("REJECTED", idnumber, r.course_code, f"{r.reason}; confirmed not in Moodle"))

    passed = bad == 0
    dest = workdir.processed if passed else workdir.failed
    dest.mkdir(parents=True, exist_ok=True)
    verdict = "VERIFIED" if passed else "PROBLEMS FOUND"
    headline = (f"{verdict}: {ok} of {len(plan.courses)} planned course(s) present and correct, "
                f"{absent_ok} rejected row(s) confirmed absent, {bad} problem(s).")

    md = [f"# Run report: {plan.source_file}", "",
          f"- Plan: {plan.plan_id}", f"- Moodle: {plan.site_name} ({plan.moodle_url})",
          f"- Term: {plan.term_name} ({plan.term_code})", f"- Result: **{headline}**", "",
          "| Outcome | Course | Code | Detail |", "|---|---|---|---|"]
    md += [f"| {o} | {s} | {cc} | {d.replace('|', '/')} |" for o, s, cc, d in rows]
    (dest / f"{plan.plan_id}-report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["outcome", "course", "course_code", "detail"])
    w.writerows(rows)
    (dest / f"{plan.plan_id}-report.csv").write_text(buf.getvalue(), encoding="utf-8")

    src = workdir.inbox / plan.source_file
    if src.is_file():
        shutil.move(str(src), str(dest / plan.source_file))

    where = "processed" if passed else "failed"
    lines = [headline, f"Report and source file saved in the {where} folder as {plan.plan_id}-report.md/.csv."]
    lines += [f"- {s} ({cc}): {d}" for o, s, cc, d in rows if o == "PROBLEM"]
    return VerifyResult(passed, "\n".join(lines))
