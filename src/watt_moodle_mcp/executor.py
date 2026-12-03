"""Carry out a saved plan: categories first, then courses in batches. Dry-run by default."""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .moodle_client import MoodleAPI, MoodleError
from .plan import Plan, PlanError, PlannedCourse, save_plan, sha256_file
from .planner import find_category, find_course_by


def _audit(log: Path, plan_id: str, function: str, idnumbers: list[str], result: str,
           moodle_ids: list[int] | None = None, message: str = "") -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "plan_id": plan_id,
             "function": function, "idnumbers": idnumbers, "result": result,
             "moodle_ids": moodle_ids or [], "message": message}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _course_payload(c: PlannedCourse, category_id: int) -> dict:
    return {"fullname": c.fullname, "shortname": c.shortname, "idnumber": c.idnumber,
            "categoryid": category_id, "startdate": c.startdate, "enddate": c.enddate,
            "visible": 0, "format": "topics"}


def check_runnable(plan: Plan, source: Path | None) -> None:
    if plan.status == "executed":
        raise PlanError(f"Plan {plan.plan_id} has already been run. Call verify_term_shells, "
                        "or make a new plan with plan_term_shells.")
    if source is None or not source.is_file():
        raise PlanError(f"The source file {plan.source_file} is no longer in the inbox. "
                        "Put it back, or make a new plan.")
    if sha256_file(source) != plan.source_sha256:
        raise PlanError(f"{plan.source_file} has changed since plan {plan.plan_id} was made. "
                        "Make a new plan with plan_term_shells.")


PREVIEW_LIST_MAX = 40
PREVIEW_SAMPLE = 10


def write_preview_csv(plan: Plan, plans_dir: Path) -> Path:
    """Write every course the plan would create to plans/<plan_id>-preview.csv."""
    path = plans_dir / f"{plan.plan_id}-preview.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["line", "shortname", "fullname", "category"])
        for c in plan.courses:
            if c.status == "ready":
                w.writerow([c.line, c.shortname, c.fullname, c.category_idnumber])
    return path


def describe_dry_run(plan: Plan, plans_dir: Path | None = None) -> str:
    cats = [c for c in plan.categories if c.status == "to_create"]
    ready = [c for c in plan.courses if c.status == "ready"]
    lines = [f"DRY RUN for plan {plan.plan_id}: nothing was changed in Moodle.",
             f"Would create {len(cats)} categor{'y' if len(cats) == 1 else 'ies'} and {len(ready)} hidden course(s)."]
    lines += [f"- category {c.name} ({c.idnumber})" for c in cats]
    if len(ready) <= PREVIEW_LIST_MAX:
        lines += [f"- course {c.shortname}: {c.fullname} in {c.category_idnumber}" for c in ready]
    else:
        per_cat = Counter(c.category_idnumber for c in ready)
        lines += [f"{n} course(s) in {cat}." for cat, n in sorted(per_cat.items())]
        lines.append(f"First {PREVIEW_SAMPLE} of {len(ready)} courses:")
        lines += [f"- course {c.shortname}: {c.fullname} in {c.category_idnumber}" for c in ready[:PREVIEW_SAMPLE]]
    if plans_dir is not None:
        lines.append(f"Full list of courses saved for the admin: {write_preview_csv(plan, plans_dir)}")
    lines.append(f"Next step: show this preview to the user and ask if they want to go ahead. Only if they say yes, call create_term_shells with plan_id {plan.plan_id}.")
    return "\n".join(lines)


def execute_plan(plan: Plan, moodle: MoodleAPI, *, source: Path | None, plans_dir: Path,
                 audit_log: Path, dry_run: bool = True, batch_size: int = 10) -> str:
    check_runnable(plan, source)
    if dry_run:
        return describe_dry_run(plan, plans_dir)

    plan.status = "executing"
    save_plan(plan, plans_dir)

    for cat in plan.categories:
        if cat.status != "to_create":
            continue
        existing = find_category(moodle, cat.idnumber)
        if existing:
            cat.status, cat.moodle_id = "exists", int(existing["id"])
            continue
        parent_id = 0 if cat.parent_idnumber is None else plan.category(cat.parent_idnumber).moodle_id
        try:
            [created] = moodle.call("core_course_create_categories", {"categories": [
                {"name": cat.name, "parent": parent_id, "idnumber": cat.idnumber}]})
        except MoodleError as e:
            _audit(audit_log, plan.plan_id, "core_course_create_categories", [cat.idnumber], "error", message=str(e))
            save_plan(plan, plans_dir)
            raise PlanError(f"Could not create category {cat.name} ({cat.idnumber}): {e}. "
                            "No courses were created. Fix the problem and call create_term_shells again.") from None
        cat.status, cat.moodle_id = "created", int(created["id"])
        _audit(audit_log, plan.plan_id, "core_course_create_categories", [cat.idnumber], "ok", [cat.moodle_id])
        save_plan(plan, plans_dir)

    pending = [c for c in plan.courses if c.status == "ready"]
    for start in range(0, len(pending), batch_size):
        batch = []
        for c in pending[start:start + batch_size]:
            existing = find_course_by(moodle, "idnumber", c.idnumber)
            if existing:
                c.status, c.moodle_id = "already_exists", int(existing["id"])
                c.message = "Already existed at run time; left alone."
            else:
                batch.append(c)
        if batch:
            _create_batch(plan, moodle, batch, audit_log)
        save_plan(plan, plans_dir)

    plan.status = "executed"
    save_plan(plan, plans_dir)
    failed = [c for c in plan.courses if c.status == "failed"]
    lines = [f"Plan {plan.plan_id} run complete: {plan.count('created')} course(s) created, "
             f"{plan.count('already_exists')} already existed, {len(failed)} failed."]
    lines += [f"- FAILED {c.shortname} ({c.course_code}): {c.message}" for c in failed]
    lines.append(f"Next step: call verify_term_shells with plan_id {plan.plan_id}.")
    return "\n".join(lines)


def _create_batch(plan: Plan, moodle: MoodleAPI, batch: list[PlannedCourse], audit_log: Path) -> None:
    def payload(c: PlannedCourse) -> dict:
        return _course_payload(c, plan.category(c.category_idnumber).moodle_id)

    ids = [c.idnumber for c in batch]
    try:
        created = moodle.call("core_course_create_courses", {"courses": [payload(c) for c in batch]})
    except MoodleError as e:
        _audit(audit_log, plan.plan_id, "core_course_create_courses", ids, "error", message=str(e))
        if len(batch) == 1:
            batch[0].status, batch[0].message = "failed", str(e)
            return
        for c in batch:  # retry one at a time so one bad row cannot sink the rest
            _create_batch(plan, moodle, [c], audit_log)
        return
    by_short = {row["shortname"]: int(row["id"]) for row in created}
    for c in batch:
        c.status, c.moodle_id = "created", by_short.get(c.shortname)
    _audit(audit_log, plan.plan_id, "core_course_create_courses", ids, "ok", [c.moodle_id for c in batch])
