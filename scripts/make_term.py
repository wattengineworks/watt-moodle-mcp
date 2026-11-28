"""Make a fresh fake SIS export for any term, for repeatable end-to-end tests.

Copies tests/fixtures/sis_export_202710.csv (36 rows, 4 deliberate flaws) and re-dates it:
  term code = YYYY + season (10 Winter, 50 Summer, 90 Fall), e.g. 202810.
Writes sis_export_<term>.csv into the work folder's inbox (or --out).

Usage (from the project folder):
  uv run python scripts\\make_term.py 202810
  uv run python scripts\\make_term.py 202850 --out C:\\some\\folder
Work folder: env WATT_MOODLE_WORKDIR, else the default next to the project.
Refuses to overwrite an existing file. Every term you create must also be a term that
does not yet exist in Moodle, or the plan will report "already exist".
"""
from __future__ import annotations

import argparse
import calendar
import csv
import io
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parent / "tests" / "fixtures" / "sis_export_202710.csv"
DEFAULT_WORKDIR = Path(r"C:\Users\glenn\Claude\Projects\watt-moodle-mcp-work")
BASE_YEAR = 2027
SEASON_OFFSET = {"10": 0, "50": 4, "90": 8}


def _shift(date: str, months: int) -> str:
    y, m, d = map(int, date.split("-"))
    total = y * 12 + (m - 1) + months
    y, m = divmod(total, 12)
    m += 1
    return f"{y:04d}-{m:02d}-{min(d, calendar.monthrange(y, m)[1]):02d}"


def make_term_csv(term_code: str, fixture: Path = FIXTURE) -> str:
    """Return the CSV text for `term_code` (raises ValueError for a bad term code)."""
    m = re.fullmatch(r"(\d{4})(10|50|90)", term_code)
    if not m:
        raise ValueError(f"Term code {term_code!r} must be YYYY10, YYYY50 or YYYY90 (e.g. 202810).")
    months = (int(m.group(1)) - BASE_YEAR) * 12 + SEASON_OFFSET[m.group(2)]
    rows = list(csv.reader(io.StringIO(fixture.read_text(encoding="utf-8-sig"))))
    head = rows[0]
    out = [head]
    for r in rows[1:]:
        r = list(r)
        r[head.index("term_code")] = term_code
        for col in ("start_date", "end_date"):
            r[head.index(col)] = _shift(r[head.index(col)], months)
        out.append(r)
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(out)
    return buf.getvalue()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("term_code")
    ap.add_argument("--out", type=Path, help="folder to write into (default: work folder inbox)")
    args = ap.parse_args(argv)
    try:
        text = make_term_csv(args.term_code)
    except ValueError as e:
        print(f"ERROR: {e}")
        return 2
    folder = args.out or Path(os.environ.get("WATT_MOODLE_WORKDIR", DEFAULT_WORKDIR)) / "inbox"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"sis_export_{args.term_code}.csv"
    if target.exists():
        print(f"ERROR: {target} already exists; not overwriting.")
        return 2
    target.write_text(text, encoding="utf-8", newline="")
    print(f"Wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
