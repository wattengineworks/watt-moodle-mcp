"""Large SIS files: the model only gets a short summary; the full lists go to files in plans/."""

import csv
import re
import sys
from pathlib import Path

import pytest

from watt_moodle_mcp.tools import Tools

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from make_big_term import HEADER, make_rows  # noqa: E402


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def plan_id_of(text: str) -> str:
    return re.search(r"Plan (\S+) for", text).group(1)


@pytest.fixture
def big_source(workdir) -> Path:
    for p in workdir.inbox.iterdir():
        p.unlink()
    path = workdir.inbox / "sis_export_203410.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        w.writerows(make_rows("203410", 2000))
    return path


def test_small_plan_writes_rejected_csv(config, moodle, workdir, source):
    t = Tools(config, moodle)
    text = t.plan_term_shells(source.name)
    pid = plan_id_of(text)
    rejected = workdir.plans / f"{pid}-rejected.csv"
    assert rejected.exists() and str(rejected) in text
    rows = read_csv(rejected)
    assert [r["line"] for r in rows] == ["34", "35", "36", "37"]
    assert set(rows[0]) == {"line", "crn", "course_code", "reason"}
    assert "line 37" in text  # small files still list every rejected row in the chat


def test_small_preview_unchanged_plus_file(config, moodle, workdir, source):
    t = Tools(config, moodle)
    pid = plan_id_of(t.plan_term_shells(source.name))
    text = t.preview_term_shells(pid)
    assert "32 hidden course(s)" in text
    assert text.count("- course ") == 32  # the demo still shows every course
    preview = workdir.plans / f"{pid}-preview.csv"
    assert preview.exists() and str(preview) in text
    assert len(read_csv(preview)) == 32
    assert not moodle.courses


def test_big_file_stays_small_for_the_model(config, moodle, workdir, big_source):
    t = Tools(config, moodle)
    planned = t.plan_term_shells(big_source.name)
    pid = plan_id_of(planned)
    assert "1960 course(s) ready" in planned and "40 row(s) rejected" in planned
    assert planned.count("- line ") == 20 and "20 more" in planned
    assert len(planned) < 4000
    assert len(read_csv(workdir.plans / f"{pid}-rejected.csv")) == 40

    preview = t.preview_term_shells(pid)
    assert "1960 hidden course(s)" in preview
    assert preview.count("- course ") == 10  # a sample, not the whole list
    assert "COMP" in preview and "course(s) in 203410." in preview  # counts per department
    assert len(preview) < 6000
    full = read_csv(workdir.plans / f"{pid}-preview.csv")
    assert len(full) == 1960 and {"shortname", "fullname", "category", "line"} <= set(full[0])
    assert not moodle.courses


def test_parallel_lookups_keep_order(moodle):
    from watt_moodle_mcp.planner import find_courses_by_idnumber
    for n in (3, 7, 11):
        moodle.courses[n] = {"id": n, "idnumber": f"{n}.203410", "shortname": f"{n}.203410",
                             "categoryid": 1, "visible": 0}
    wanted = [f"{n}.203410" for n in range(1, 15)]
    found = find_courses_by_idnumber(moodle, wanted)
    assert [f["id"] if f else None for f in found] == [n if n in (3, 7, 11) else None for n in range(1, 15)]
