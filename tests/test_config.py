from pathlib import Path

import pytest

from watt_moodle_mcp.config import ConfigError, default_workdir, load_config


def write(tmp_path: Path, text: str) -> Path:
    (tmp_path / "config.toml").write_text(text, encoding="utf-8")
    return tmp_path


def test_loads_file_values(tmp_path):
    wd = write(tmp_path, 'moodle_url = "https://m.example.edu/"\nmoodle_token = "abc"\n'
               'timezone = "America/Winnipeg"\n[departments]\nBIOL = "Biology"\n')
    cfg = load_config(wd, env={})
    assert cfg.moodle_url == "https://m.example.edu"
    assert cfg.moodle_token == "abc"
    assert cfg.batch_size == 10
    assert cfg.timezone == "America/Winnipeg"
    assert cfg.departments == {"BIOL": "Biology"}


def test_env_overrides_file(tmp_path):
    wd = write(tmp_path, 'moodle_url = "https://a.example"\nmoodle_token = "file"\n')
    cfg = load_config(wd, env={"MOODLE_URL": "https://b.example", "MOODLE_TOKEN": "env"})
    assert (cfg.moodle_url, cfg.moodle_token) == ("https://b.example", "env")


def test_missing_token_is_clear(tmp_path):
    wd = write(tmp_path, 'moodle_url = "https://a.example"\n')
    with pytest.raises(ConfigError, match="moodle_token"):
        load_config(wd, env={})


def test_http_refused_unless_allowed(tmp_path):
    wd = write(tmp_path, 'moodle_url = "http://a.example"\nmoodle_token = "t"\n')
    with pytest.raises(ConfigError, match="https"):
        load_config(wd, env={})
    wd = write(tmp_path, 'moodle_url = "http://a.example"\nmoodle_token = "t"\nallow_insecure_http = true\n')
    assert load_config(wd, env={}).allow_insecure_http is True


def test_bad_timezone(tmp_path):
    wd = write(tmp_path, 'moodle_url = "https://a"\nmoodle_token = "t"\ntimezone = "Mars/Base"\n')
    with pytest.raises(ConfigError, match="timezone"):
        load_config(wd, env={})


def test_default_workdir_env(tmp_path):
    assert default_workdir({"WATT_MOODLE_WORKDIR": str(tmp_path)}) == tmp_path
    assert default_workdir({}).name == "watt-moodle"
