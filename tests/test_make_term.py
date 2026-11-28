import importlib.util
from pathlib import Path

import pytest

from watt_moodle_mcp.sis_csv import parse_sis_csv

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "make_term.py"
spec = importlib.util.spec_from_file_location("make_term", SCRIPT)
make_term = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_term)


@pytest.mark.parametrize("term", ["202710", "202750", "202790", "202810", "203090"])
def test_generated_term_has_32_ready_and_4_rejected(tmp_path, term):
    f = tmp_path / f"sis_export_{term}.csv"
    f.write_text(make_term.make_term_csv(term), encoding="utf-8", newline="")
    result = parse_sis_csv(f)
    assert result.term_code == term
    assert len(result.valid) == 32
    assert len(result.rejected) == 4


def test_accents_survive(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text(make_term.make_term_csv("202810"), encoding="utf-8", newline="")
    assert any("Théâtre & Performance" in r.title for r in parse_sis_csv(f).valid)


@pytest.mark.parametrize("bad", ["2027", "202720", "abcdef", "20271", "2027100"])
def test_bad_term_code_rejected(bad):
    with pytest.raises(ValueError):
        make_term.make_term_csv(bad)


def test_cli_writes_once_and_refuses_overwrite(tmp_path):
    assert make_term.main(["202810", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "sis_export_202810.csv").exists()
    assert make_term.main(["202810", "--out", str(tmp_path)]) == 2
