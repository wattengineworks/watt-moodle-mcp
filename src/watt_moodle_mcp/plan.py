"""The saved plan: what was validated, what exists, what will be created. Stored as JSON."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .sis_csv import Rejection


class PlanError(Exception):
    """A plan cannot be used as asked. Message is safe to show."""


@dataclass
class PlannedCategory:
    idnumber: str
    name: str
    parent_idnumber: str | None  # None = top level
    status: str  # exists | to_create | created
    moodle_id: int | None = None


@dataclass
class PlannedCourse:
    line: int
    crn: str
    course_code: str
    idnumber: str
    shortname: str
    fullname: str
    category_idnumber: str
    startdate: int
    enddate: int
    instructor_username: str
    instructor_email: str
    status: str = "ready"  # ready | created | already_exists | failed
    moodle_id: int | None = None
    message: str = ""


@dataclass
class Plan:
    plan_id: str
    created_at: str
    source_file: str
    source_sha256: str
    moodle_url: str
    site_name: str
    term_code: str
    term_name: str
    status: str  # planned | executing | executed
    categories: list[PlannedCategory] = field(default_factory=list)
    courses: list[PlannedCourse] = field(default_factory=list)
    rejected: list[Rejection] = field(default_factory=list)

    def category(self, idnumber: str) -> PlannedCategory:
        return next(c for c in self.categories if c.idnumber == idnumber)

    def count(self, status: str) -> int:
        return sum(1 for c in self.courses if c.status == status)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_plan(plan: Plan, plans_dir: Path) -> Path:
    plans_dir.mkdir(parents=True, exist_ok=True)
    path = plans_dir / f"{plan.plan_id}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(asdict(plan), indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def load_plan(plan_id: str, plans_dir: Path) -> Plan:
    if not plan_id or Path(plan_id).name != plan_id or "\\" in plan_id:
        raise PlanError(f"Not a valid plan id: {plan_id!r}")
    path = plans_dir / f"{plan_id}.json"
    if not path.is_file():
        raise PlanError(f"No plan named {plan_id}. Call plan_term_shells first.")
    d = json.loads(path.read_text(encoding="utf-8"))
    return Plan(
        **{k: v for k, v in d.items() if k not in ("categories", "courses", "rejected")},
        categories=[PlannedCategory(**c) for c in d["categories"]],
        courses=[PlannedCourse(**c) for c in d["courses"]],
        rejected=[Rejection(**r) for r in d["rejected"]],
    )
