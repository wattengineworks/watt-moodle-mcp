import pytest

from watt_moodle_mcp.workdir import SUBDIRS, Workdir, WorkdirError


def test_ensure_creates_subdirs(tmp_path):
    wd = Workdir(tmp_path / "work")
    wd.ensure()
    assert all((tmp_path / "work" / s).is_dir() for s in SUBDIRS)


def test_inbox_file_and_listing(tmp_path):
    wd = Workdir(tmp_path)
    wd.ensure()
    (wd.inbox / "a.csv").write_text("x", encoding="utf-8")
    assert wd.inbox_file("a.csv") == (wd.inbox / "a.csv").resolve()
    [entry] = wd.list_inbox()
    assert (entry.name, entry.size_bytes) == ("a.csv", 1)


@pytest.mark.parametrize("bad", ["../config.toml", "..", "", "sub/a.csv", "C:\\x.csv", "/etc/passwd"])
def test_rejects_paths(tmp_path, bad):
    wd = Workdir(tmp_path)
    wd.ensure()
    with pytest.raises(WorkdirError):
        wd.inbox_file(bad)


def test_missing_file(tmp_path):
    wd = Workdir(tmp_path)
    wd.ensure()
    with pytest.raises(WorkdirError, match="list_inbox"):
        wd.inbox_file("nope.csv")
