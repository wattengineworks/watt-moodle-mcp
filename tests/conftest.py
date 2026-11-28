import shutil
from pathlib import Path

import pytest

from fake_moodle import FakeMoodle
from watt_moodle_mcp.config import Config
from watt_moodle_mcp.workdir import Workdir

FIXTURE = Path(__file__).parent / "fixtures" / "sis_export_202710.csv"


@pytest.fixture
def workdir(tmp_path) -> Workdir:
    wd = Workdir(tmp_path / "work")
    wd.ensure()
    shutil.copy(FIXTURE, wd.inbox / FIXTURE.name)
    return wd


@pytest.fixture
def config(workdir) -> Config:
    return Config(moodle_url="https://m.example", moodle_token="t", workdir=workdir.root,
                  batch_size=10, timezone="America/Winnipeg", departments={"BIOL": "Biology"})


@pytest.fixture
def moodle() -> FakeMoodle:
    return FakeMoodle()


@pytest.fixture
def source(workdir) -> Path:
    return workdir.inbox / FIXTURE.name
