"""Build a plan from an SIS CSV: validate rows, check Moodle for what already exists."""

from __future__ import annotations

import csv
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import Config
from .moodle_client import MoodleAPI
from .plan import Plan, PlannedCategory, PlannedCourse, sha256_file
from .sis_csv import parse_sis_csv, term_name


def find_category(moodle: MoodleAPI, idnumber: str) -> dict | None:
    result = moodle.call("core_course_get_categories", {
        "criteria": [{"key": "idnumber", "value": idnumber}], "addsubcategories": 0})
    return result[0] if result else None


def find_course_by(moodle: MoodleAPI, field: str, value: str) -> dict | None:
    result = moodle.call("core_course_get_courses_by_field", {"field": field, "value": value})
    courses = (result or {}).get("courses") or []
    return courses[0] if courses else None


LOOKUP_WORKERS = 6


def find_courses_by_idnumber(moodle: MoodleAPI, idnumbers: list[str]) -> list[dict | None]:
    """Look up many courses by ID number, a few at a time (read only), keeping the input order."""
    if len(idnumbers) < 2:
        return [find_course_by(moodle, "idnumber", i) for i in idnumbers]
    with ThreadPoolExecutor(max_workers=LOOKUP_WORKERS) as pool:
        return list(pool.map(lambda i: find_course_by(moodle, "idnumber", i), idnumbers))


def new_plan_id(now: datetime) -> str:
    return now.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def build_plan(source: Path, moodle: MoodleAPI, config: Config, *, now: datetime | None = None) -> Plan:
    now = now or datetime.now(timezone.utc)
    parsed = parse_sis_csv(source)
    site = moodle.call("core_webservice_get_site_info")
    tz = ZoneInfo(config.timezone)

    plan = Plan(
        plan_id=new_plan_id(now), created_at=now.isoformat(timespec="seconds"),
        source_file=source.name, source_sha256=sha256_file(source),
        moodle_url=config.moodle_url, site_name=str(site.get("sitename", "")),
        term_code=parsed.term_code, term_name=term_name(parsed.term_code),
        status="planned", rejected=list(parsed.rejected),
    )
    if not parsed.valid:
        return plan

    wanted = [PlannedCategory(parsed.term_code, plan.term_name, None, "to_create")]
    for dept in sorted({r.department for r in parsed.valid}):
        wanted.append(PlannedCategory(f"{parsed.term_code}.{dept}",
                                      config.departments.get(dept, dept), parsed.term_code, "to_create"))
    for cat in wanted:
        existing = find_category(moodle, cat.idnumber)
        if existing:
            cat.status, cat.moodle_id = "exists", int(existing["id"])
    plan.categories = wanted

    found = find_courses_by_idnumber(moodle, [row.idnumber for row in parsed.valid])
    for row, existing in zip(parsed.valid, found):
        course = PlannedCourse(
            line=row.line, crn=row.crn, course_code=row.course_code, idnumber=row.idnumber,
            shortname=row.shortname, fullname=row.fullname,
            category_idnumber=f"{row.term_code}.{row.department}",
            startdate=int(datetime.combine(row.start_date, time(0), tz).timestamp()),
            enddate=int(datetime.combine(row.end_date, time(0), tz).timestamp()),
            instructor_username=row.instructor_username, instructor_email=row.instructor_email,
        )
        if existing:
            course.status, course.moodle_id = "already_exists", int(existing["id"])
            course.message = "A course with this ID number already exists; it will be left alone."
        plan.courses.append(course)
    return plan


REJECTED_LIST_MAX = 20


def write_rejected_csv(plan: Plan, plans_dir: Path) -> Path | None:
    """Write every rejected row to plans/<plan_id>-rejected.csv (for the admin, not the model)."""
    if not plan.rejected:
        return None
    path = plans_dir / f"{plan.plan_id}-rejected.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["line", "crn", "course_code", "reason"])
        w.writerows([r.line, r.crn, r.course_code, r.reason] for r in plan.rejected)
    return path


def summarize_plan(plan: Plan, rejected_file: Path | None = None) -> str:
    ready = plan.count("ready")
    lines = [
        f"Plan {plan.plan_id} for {plan.source_file} ({plan.term_name}) on {plan.site_name or plan.moodle_url}:",
        f"{ready} course(s) ready to create, {plan.count('already_exists')} already exist, "
        f"{len(plan.rejected)} row(s) rejected.",
    ]
    new_cats = [c for c in plan.categories if c.status == "to_create"]
    if new_cats:
        lines.append("Categories to create: " + ", ".join(f"{c.name} ({c.idnumber})" for c in new_cats))
    if plan.rejected:
        lines.append("Rejected rows:")
        shown = plan.rejected[:REJECTED_LIST_MAX]
        lines += [f"- line {r.line} {r.course_code or '(no code)'} CRN {r.crn or '?'}: {r.reason}" for r in shown]
        if len(plan.rejected) > len(shown):
            lines.append(f"...and {len(plan.rejected) - len(shown)} more.")
        if rejected_file:
            lines.append(f"Full list of rejected rows saved for the admin: {rejected_file}")
    if ready:
        lines.append(f"Next step: call preview_term_shells with plan_id {plan.plan_id}.")
    else:
        lines.append("Nothing to create.")
    return "\n".join(lines)
