"""Load and validate configuration from <workdir>/config.toml and environment variables."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ConfigError(Exception):
    """Configuration is missing or invalid. The message is safe to show to the user."""


@dataclass(frozen=True)
class Config:
    moodle_url: str
    moodle_token: str
    workdir: Path
    allow_insecure_http: bool = False
    batch_size: int = 10
    timezone: str = "UTC"
    departments: dict[str, str] = field(default_factory=dict)


def default_workdir(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    raw = env.get("WATT_MOODLE_WORKDIR")
    return Path(raw) if raw else Path.home() / "watt-moodle"


def load_config(workdir: Path, env: Mapping[str, str] | None = None) -> Config:
    env = os.environ if env is None else env
    path = workdir / "config.toml"
    data: dict = {}
    if path.exists():
        try:
            with path.open("rb") as f:
                data = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise ConfigError(f"config.toml is not valid TOML: {e}") from None

    url = (env.get("MOODLE_URL") or data.get("moodle_url") or "").strip().rstrip("/")
    token = (env.get("MOODLE_TOKEN") or data.get("moodle_token") or "").strip()
    missing = [n for n, v in (("moodle_url", url), ("moodle_token", token)) if not v]
    if missing:
        raise ConfigError(
            f"Missing {', '.join(missing)}. Set it in {path} or as MOODLE_URL / MOODLE_TOKEN."
        )

    allow_insecure = bool(data.get("allow_insecure_http", False))
    if not url.startswith("https://") and not allow_insecure:
        raise ConfigError(
            "moodle_url must start with https://. For a private dev server only, "
            "set allow_insecure_http = true in config.toml."
        )
    if not url.startswith(("https://", "http://")):
        raise ConfigError("moodle_url must start with https:// or http://")

    batch_size = data.get("batch_size", 10)
    if not isinstance(batch_size, int) or not 1 <= batch_size <= 50:
        raise ConfigError("batch_size must be a whole number from 1 to 50")

    tz = str(data.get("timezone", "UTC"))
    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError(f"Unknown timezone {tz!r}. Use a name like 'America/Winnipeg'.") from None

    departments = data.get("departments", {})
    if not isinstance(departments, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in departments.items()
    ):
        raise ConfigError("[departments] must map codes to names, e.g. BIOL = \"Biology\"")

    return Config(
        moodle_url=url,
        moodle_token=token,
        workdir=workdir,
        allow_insecure_http=allow_insecure,
        batch_size=batch_size,
        timezone=tz,
        departments=dict(departments),
    )


CONFIG_TEMPLATE = """\
# watt-moodle-mcp configuration. Keep this file private: it holds your Moodle token.
moodle_url = "https://moodle.example.edu"
moodle_token = ""

# Only for a private dev server without HTTPS:
allow_insecure_http = false

# Courses created per Moodle call:
batch_size = 10

# Course start/end dates are midnight in this time zone:
timezone = "America/Winnipeg"

# Optional: department code -> category name. Codes not listed use the code as the name.
[departments]
BIOL = "Biology"
CHEM = "Chemistry"
"""
