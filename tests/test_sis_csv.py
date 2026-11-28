from datetime import date
from pathlib import Path

import pytest

from watt_moodle_mcp.sis_csv import CsvFileError, parse_sis_csv, term_name

FIXTURE = Path(__file__).parent / "fixtures" / "sis_export_202710.csv"


def test_fixture_matches_answer_key():
    result = parse_sis_csv(FIXTURE)
    assert result.term_code == "202710"
    assert len(result.valid) == 32
    by_crn = {r.crn: r.reason for r in result.rejected}
    assert set(by_crn) == {"10110", "10990", "10991", "10992"}
    assert "Duplicate CRN 10110" in by_crn["10110"]
    assert "instructor_username" in by_crn["10990"]
    assert "before start date" in by_crn["10991"]
    assert "full name" in by_crn["10992"]
    assert [r.line for r in result.rejected] == [34, 35, 36, 37]


def test_first_duplicate_kept_and_accents_survive():
    result = parse_sis_csv(FIXTURE)
    chem = [r for r in result.valid if r.crn == "10110"]
    assert len(chem) == 1 and chem[0].line < 34
    engl = next(r for r in result.valid if r.course_code == "ENGL-3030-A01")
    assert "Théâtre & Performance" in engl.fullname


def test_mapping():
    row = parse_sis_csv(FIXTURE).valid[0]
    assert row.shortname == row.idnumber == "10101.202710"
    assert row.fullname == "BIOL-1010-A01 - Introductory Biology"
    assert row.start_date == date(2027, 1, 11)


def write(tmp_path, body: str) -> Path:
    header = ("term_code,crn,subject,course_number,section,course_code,title,"
              "instructor_username,instructor_email,start_date,end_date,department\n")
    p = tmp_path / "x.csv"
    p.write_text(header + body, encoding="utf-8")
    return p


def test_term_mismatch_and_bad_date(tmp_path):
    p = write(tmp_path,
              "202710,1,A,1,A01,A-1-A01,T,u,,2027-01-11,2027-04-23,A\n"
              "202750,2,A,1,A02,A-1-A02,T,u,,2027-01-11,2027-04-23,A\n"
              "202710,3,A,1,A03,A-1-A03,T,u,,11/01/2027,2027-04-23,A\n")
    rej = {r.crn: r.reason for r in parse_sis_csv(p).rejected}
    assert "does not match" in rej["2"]
    assert "YYYY-MM-DD" in rej["3"]


def test_bad_encoding_and_missing_column(tmp_path):
    p = tmp_path / "latin.csv"
    p.write_bytes("term_code,crn\n202710,Th\xe9\n".encode("latin-1"))
    with pytest.raises(CsvFileError, match="UTF-8"):
        parse_sis_csv(p)
    p.write_text("term_code,crn\n", encoding="utf-8")
    with pytest.raises(CsvFileError, match="missing column"):
        parse_sis_csv(p)


def test_term_name():
    assert term_name("202710") == "Winter 2027"
    assert term_name("202650") == "Summer 2026"
    assert term_name("202690") == "Fall 2026"
    assert term_name("ABC") == "ABC"
