"""Make a large fake SIS export (hundreds or thousands of rows) for scale tests.

Fake data only. About 1 in 50 rows is deliberately flawed, cycling through the same four
flaw types as the small fixture: duplicate CRN, missing instructor_username, end date
before start date, and a course full name longer than Moodle's 254 characters.

Usage (from the project folder):
  uv run python scripts\\make_big_term.py 203410 500 --out C:\\Users\\glenn\\watt-moodle-test\\inbox
Term code = YYYY + 10 (Winter), 50 (Summer) or 90 (Fall). Refuses to overwrite a file.
"""
from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from pathlib import Path

HEADER = ["term_code", "crn", "subject", "course_number", "section", "course_code", "title",
          "instructor_username", "instructor_email", "start_date", "end_date", "department"]
SUBJECTS = {
    "BIOL": "Biology", "CHEM": "Chemistry", "COMP": "Computing", "ECON": "Economics",
    "ENGL": "English", "HIST": "History", "MATH": "Mathematics", "PSYC": "Psychology",
    "PHYS": "Physics", "SOCI": "Sociology", "PHIL": "Philosophy", "GEOG": "Geography",
    "ACCT": "Accounting", "MGMT": "Management", "NURS": "Nursing", "EDUC": "Education",
    "MUSC": "Music", "ARTS": "Fine Arts", "STAT": "Statistics", "LANG": "Languages",
}
LEVELS = ["Introduction to", "Foundations of", "Topics in", "Methods in", "Advanced", "Seminar in"]
TERM_DATES = {"10": ("01-11", "04-23"), "50": ("05-04", "08-14"), "90": ("09-08", "12-18")}
FIRST = ["alee", "bnguyen", "csingh", "dmartin", "ebrown", "fwilson", "gtaylor", "hwhite",
         "ijones", "kclark", "lwong", "mlopez", "nkhan", "opatel", "pchen", "rsmith"]


def make_rows(term_code: str, count: int, seed: int = 7) -> list[list[str]]:
    m = re.fullmatch(r"(\d{4})(10|50|90)", term_code)
    if not m:
        raise ValueError(f"Term code {term_code!r} must be YYYY10, YYYY50 or YYYY90.")
    year, season = m.group(1), m.group(2)
    start, end = (f"{year}-{d}" for d in TERM_DATES[season])
    rng = random.Random(seed)
    subjects = list(SUBJECTS)
    rows: list[list[str]] = []
    crn = 20001
    flaw = 0
    for i in range(count):
        subj = subjects[i % len(subjects)]
        num = 1000 + (i // len(subjects)) * 10 % 4000 + 10
        sect = f"A{(i // (len(subjects) * 40)) + 1:02d}"
        code = f"{subj}-{num}-{sect}"
        title = f"{rng.choice(LEVELS)} {SUBJECTS[subj]} {num}"
        user = rng.choice(FIRST) + str(rng.randint(1, 99))
        row = [term_code, str(crn), subj, str(num), sect, code, title, user,
               f"{user}@example.edu", start, end, subj]
        if i % 50 == 49:
            kind = flaw % 4
            flaw += 1
            if kind == 0 and rows:
                row[1] = rows[-1][1]                 # duplicate CRN
            elif kind == 1:
                row[7] = ""                          # missing instructor_username
            elif kind == 2:
                row[9], row[10] = end, start         # end date before start date
            else:
                row[6] = "Long title " + "x" * 300   # full name over 254 characters
        rows.append(row)
        crn += 1
    return rows


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("term_code")
    ap.add_argument("count", type=int)
    ap.add_argument("--out", required=True, help="Folder to write sis_export_<term>.csv into")
    args = ap.parse_args(argv)
    out = Path(args.out) / f"sis_export_{args.term_code}.csv"
    if out.exists():
        print(f"Refusing to overwrite {out}", file=sys.stderr)
        return 1
    rows = make_rows(args.term_code, args.count)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"Wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
