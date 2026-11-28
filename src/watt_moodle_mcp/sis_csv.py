"""Parse and validate an SIS export CSV. Pure code: no Moodle, no network."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REQUIRED_COLUMNS = (
    "term_code", "crn", "subject", "course_number", "section", "course_code", "title",
    "instructor_username", "instructor_email", "start_date", "end_date", "department",
)
REQUIRED_FIELDS = tuple(c for c in REQUIRED_COLUMNS if c != "instructor_email")
MAX_FULLNAME = 254
MAX_SHORTNAME = 100


class CsvFileError(Exception):
    """The whole file is unusable (encoding or header). Message is safe to show."""


@dataclass(frozen=True)
class SisRow:
    line: int
    term_code: str
    crn: str
    subject: str
    course_number: str
    section: str
    course_code: str
    title: str
    instructor_username: str
    instructor_email: str
    start_date: date
    end_date: date
    department: str

    @property
    def idnumber(self) -> str:
        return f"{self.crn}.{self.term_code}"

    @property
    def shortname(self) -> str:
        return self.idnumber

    @property
    def fullname(self) -> str:
        return f"{self.course_code} - {self.title}"


@dataclass(frozen=True)
class Rejection:
    line: int
    crn: str
    course_code: str
    reason: str


@dataclass(frozen=True)
class ParseResult:
    term_code: str
    valid: list[SisRow]
    rejected: list[Rejection]


TERM_SEASONS = {"10": "Winter", "50": "Summer", "90": "Fall"}


def term_name(term_code: str) -> str:
    """'202710' -> 'Winter 2027'. Unknown patterns return the code unchanged."""
    if len(term_code) == 6 and term_code.isdigit() and term_code[4:] in TERM_SEASONS:
        return f"{TERM_SEASONS[term_code[4:]]} {term_code[:4]}"
    return term_code


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value) if len(value) == 10 else None
    except ValueError:
        return None


def parse_sis_csv(path: Path) -> ParseResult:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise CsvFileError(f"{path.name} is not UTF-8 text. Save it as 'CSV UTF-8' and try again.") from None

    reader = csv.DictReader(text.splitlines())
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise CsvFileError(f"{path.name} is missing column(s): {', '.join(missing)}")

    rows = [{k.strip(): (v or "").strip() for k, v in r.items() if k is not None} for r in reader]
    term_code = next((r["term_code"] for r in rows if r["term_code"]), "")

    valid: list[SisRow] = []
    rejected: list[Rejection] = []
    seen_crn: dict[str, int] = {}

    for i, r in enumerate(rows):
        line = i + 2  # header is line 1

        def reject(reason: str) -> None:
            rejected.append(Rejection(line, r["crn"], r["course_code"], reason))

        empty = [f for f in REQUIRED_FIELDS if not r[f]]
        if empty:
            reject(f"Missing required field(s): {', '.join(empty)}")
            continue
        if r["term_code"] != term_code:
            reject(f"Term {r['term_code']} does not match the file's term {term_code}")
            continue
        start, end = _parse_date(r["start_date"]), _parse_date(r["end_date"])
        if start is None or end is None:
            reject("Dates must be YYYY-MM-DD")
            continue
        if end < start:
            reject(f"End date {end} is before start date {start}")
            continue
        if r["crn"] in seen_crn:
            reject(f"Duplicate CRN {r['crn']} (same as line {seen_crn[r['crn']]})")
            continue
        row = SisRow(
            line=line, term_code=r["term_code"], crn=r["crn"], subject=r["subject"],
            course_number=r["course_number"], section=r["section"], course_code=r["course_code"],
            title=r["title"], instructor_username=r["instructor_username"],
            instructor_email=r["instructor_email"], start_date=start, end_date=end,
            department=r["department"],
        )
        if len(row.fullname) > MAX_FULLNAME:
            reject(f"Course full name is {len(row.fullname)} characters; Moodle allows {MAX_FULLNAME}")
            continue
        if len(row.shortname) > MAX_SHORTNAME:
            reject(f"Short name is {len(row.shortname)} characters; Moodle allows {MAX_SHORTNAME}")
            continue
        seen_crn[row.crn] = line
        valid.append(row)

    return ParseResult(term_code=term_code, valid=valid, rejected=rejected)
