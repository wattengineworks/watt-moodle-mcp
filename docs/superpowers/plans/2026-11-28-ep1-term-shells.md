# watt-moodle-mcp Episode 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Episode 1 version of `watt-moodle-mcp`: an MCP server that turns an SIS CSV dropped in an inbox folder into verified, hidden Moodle course shells in term and department categories, using a plan, dry-run, create and verify workflow.

**Architecture:** A Python package with small single-purpose modules (config, sis_csv, workdir, moodle_client, plan, planner, executor, verifier, tools, server). The model only calls 6 tools. Validation, batching and verification happen in code. Moodle access goes through a client with a hard-coded function allowlist. Every module is tested against an in-memory `FakeMoodle`, so no real Moodle is needed until Task 10.

**Tech Stack:** Python 3.11+, uv, MCP Python SDK **2.x** (`mcp.server.mcpserver.MCPServer`), httpx, tzdata, pytest.

**Spec:** `docs/superpowers/specs/2026-11-28-ep1-term-shells-design.md` (read it first; this plan implements it).

## How this plan was made (read this)

All the code below was written and run by the planner before this plan was assembled: **44 tests passed** with `uv run pytest` on Python 3.13 and mcp 2.3.0, and a real stdio client listed the 6 tools. Copy each file **exactly**. If a test fails, the cause is almost certainly a copy error, a different working directory, or a changed dependency version. Check those before changing code. Do not "improve" the code during this plan. Open a follow-up instead.

## Global Constraints

- Repo root: `/home/claude/watt-moodle-mcp` (already exists, with the spec committed). Run every command from the repo root.
- Python package lives in `src/watt_moodle_mcp/`, tests in `tests/`. Tests import helpers from `tests/` directly (`pythonpath = ["src", "tests"]` in pyproject).
- Dependencies: exactly `mcp>=2.3,<3`, `httpx>=0.27`, `tzdata>=2024.1`. Dev: `pytest>=8`. Do not add others.
- MCP SDK 2.x: the server class is `MCPServer` from `mcp.server.mcpserver`. `FastMCP` **does not exist** in 2.x.
- Moodle functions allowed (no others, ever, in Episode 1): `core_webservice_get_site_info`, `core_course_get_categories`, `core_course_create_categories`, `core_course_get_courses_by_field`, `core_course_create_courses`.
- Moodle mapping: shortname = ID number = `<crn>.<term_code>`; full name = `<course_code> - <title>`; `visible = 0`; `format = topics`.
- Categories: term category ID number `<term_code>` (top level, named e.g. "Winter 2027"); department category ID number `<term_code>.<department>`, parent = term.
- Tool results are plain text. Errors start with `ERROR:`. Results end with a `Next step:` line where there is one.
- The token must never appear in logs, errors or the audit log.
- Git: commit at the end of every task with the message given. Do not push. Publishing is Task 11 and needs Glenn.

## Spec amendments discovered while building (already reflected in the code)

1. **MCP SDK is 2.x.** It uses `MCPServer`, not `FastMCP`.
2. **Time zone is a config key** (`timezone`, default `UTC`; Glenn's is `America/Winnipeg`). Course dates are midnight in that zone. The tz database has Winnipeg at UTC-5 in January 2027, so tests compute expected timestamps with `zoneinfo` and never use hard-coded offsets.
3. **Added capability `moodle/course:visibility`.** Creating hidden courses needs it. The role now has 7 capabilities.
4. **Duplicate-CRN rows are not separately absence-checked by verify**, because their ID number belongs to the kept first occurrence. Verify therefore reports *3* rejected rows "confirmed absent" for the fixture, and lists the duplicate as "absence not separately checked".
5. **Re-runs:** the run summary's "created" count is cumulative across resumed runs.

## File map

| File | Responsibility |
|---|---|
| `pyproject.toml`, `.gitignore`, `src/watt_moodle_mcp/__init__.py` | Packaging, entry point `watt-moodle-mcp`, pytest config |
| `src/watt_moodle_mcp/config.py` | Load and validate `config.toml` plus env vars; `CONFIG_TEMPLATE` |
| `src/watt_moodle_mcp/sis_csv.py` | Parse and validate the CSV; `term_name()` |
| `src/watt_moodle_mcp/workdir.py` | Work folder layout; safe inbox file lookup |
| `src/watt_moodle_mcp/moodle_client.py` | REST client, allowlist, error hints, token redaction, `MoodleAPI` protocol |
| `src/watt_moodle_mcp/plan.py` | Plan dataclasses, JSON save and load, SHA-256 |
| `src/watt_moodle_mcp/planner.py` | Build the plan from CSV plus Moodle lookups; summary text |
| `src/watt_moodle_mcp/executor.py` | Dry-run text; create categories then courses in batches; audit log; resume |
| `src/watt_moodle_mcp/verifier.py` | Independent check; Markdown and CSV report; move the CSV |
| `src/watt_moodle_mcp/tools.py` | The 6 tool behaviours as text-returning methods; error to text |
| `src/watt_moodle_mcp/server.py` | Register the 6 tools on `MCPServer` |
| `src/watt_moodle_mcp/__main__.py` | CLI: `serve` (default) and `init` |
| `tests/fake_moodle.py`, `tests/conftest.py` | In-memory Moodle and shared fixtures |
| `tests/fixtures/sis_export_202710.csv` | Glenn's fake SIS export (36 rows, 4 deliberate flaws) |
| `scripts/moodle_setup.php`, `docs/moodle-setup.md` | Moodle setup: scripted and by hand |
| `README.md`, `LICENSE`, `CHANGELOG.md` | Release docs |

---
### Task 1: Project scaffold and config

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/watt_moodle_mcp/__init__.py`, `src/watt_moodle_mcp/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: nothing
- Produces: `Config(moodle_url: str, moodle_token: str, workdir: Path, allow_insecure_http: bool=False, batch_size: int=10, timezone: str='UTC', departments: dict[str,str]={})` (frozen dataclass); `load_config(workdir: Path, env: Mapping|None=None) -> Config`; `default_workdir(env=None) -> Path`; `ConfigError`; `CONFIG_TEMPLATE: str`

- [ ] **Step 1: Create pyproject.toml**

Create `pyproject.toml` with exactly this content:

```toml
[project]
name = "watt-moodle-mcp"
version = "0.1.0"
description = "MCP server for safe Moodle admin automation with local AI models (Watt Engineworks)."
readme = "README.md"
license = "MIT"
requires-python = ">=3.11"
dependencies = [
    "mcp>=2.3,<3",
    "httpx>=0.27",
    "tzdata>=2024.1",
]

[project.scripts]
watt-moodle-mcp = "watt_moodle_mcp.__main__:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/watt_moodle_mcp"]

[dependency-groups]
dev = ["pytest>=8"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src", "tests"]
```

- [ ] **Step 2: Create .gitignore**

Create `.gitignore` with exactly this content:

```text
.venv/
__pycache__/
*.pyc
.pytest_cache/
dist/
config.toml
```

- [ ] **Step 3: Create the package marker**

Create `src/watt_moodle_mcp/__init__.py` with exactly this content:

```python
"""watt-moodle-mcp: safe Moodle admin automation for local AI models."""

__version__ = "0.1.0"
```

- [ ] **Step 4: Create a stub README**

`pyproject.toml` declares `readme = "README.md"`, and `uv sync` fails without it. Task 9 replaces this stub.

```bash
printf '# watt-moodle-mcp\n\nWork in progress.\n' > README.md
```

- [ ] **Step 5: Install dependencies**

Run: `uv sync`
Expected: completes without errors and creates `.venv` and `uv.lock`

- [ ] **Step 6: Write the failing test**

Create `tests/test_config.py` with exactly this content:

```python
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
```

- [ ] **Step 7: Run the test to confirm it fails**

Run: `uv run pytest tests/test_config.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'watt_moodle_mcp.config'`

- [ ] **Step 8: Write the implementation**

Create `src/watt_moodle_mcp/config.py` with exactly this content:

```python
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
```

- [ ] **Step 9: Run the tests to confirm they pass**

Run: `uv run pytest tests/test_config.py -q`
Expected: `6 passed`

- [ ] **Step 10: Commit**

```bash
git add pyproject.toml .gitignore README.md uv.lock src/watt_moodle_mcp/__init__.py src/watt_moodle_mcp/config.py tests/test_config.py
git commit -m "feat: project scaffold and config loading" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```


---

### Task 2: SIS CSV parser and validator

**Files:**
- Create: `tests/fixtures/sis_export_202710.csv` (copy), `src/watt_moodle_mcp/sis_csv.py`
- Test: `tests/test_sis_csv.py`

**Interfaces:**
- Consumes: nothing
- Produces: `SisRow` (frozen dataclass: line, term_code, crn, subject, course_number, section, course_code, title, instructor_username, instructor_email, start_date: date, end_date: date, department; properties `idnumber`, `shortname`, `fullname`); `Rejection(line: int, crn: str, course_code: str, reason: str)`; `ParseResult(term_code: str, valid: list[SisRow], rejected: list[Rejection])`; `parse_sis_csv(path: Path) -> ParseResult`; `term_name(term_code: str) -> str`; `CsvFileError`

- [ ] **Step 1: Copy the fixture**

The fixture is Glenn's fake SIS export. It is in this sandbox at `/home/claude/out/sis_export_202710.csv`, and on Glenn's PC at `C:\Users\glenn\moodle-series\data\sis_export_202710.csv`. Copy it byte for byte. Do not open it and re-save it in an editor, because the encoding test depends on the UTF-8 bytes.

```bash
mkdir -p tests/fixtures && cp /home/claude/out/sis_export_202710.csv tests/fixtures/
sha256sum tests/fixtures/sis_export_202710.csv
```
Expected SHA-256: `ef1776e2968ba511258d993bcafef1456c01a02f594a9636bd921894dbda0691`

- [ ] **Step 2: Write the failing test**

Create `tests/test_sis_csv.py` with exactly this content:

```python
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
```

- [ ] **Step 3: Run the test to confirm it fails**

Run: `uv run pytest tests/test_sis_csv.py -q`
Expected: FAIL with `ModuleNotFoundError` for `watt_moodle_mcp.sis_csv`

- [ ] **Step 4: Write the implementation**

Create `src/watt_moodle_mcp/sis_csv.py` with exactly this content:

```python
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
```

- [ ] **Step 5: Run the tests to confirm they pass**

Run: `uv run pytest tests/test_sis_csv.py -q`
Expected: `6 passed`. This is the answer key: 32 valid rows, rejections on lines 34-37 (CRNs 10110, 10990, 10991, 10992).

- [ ] **Step 6: Commit**

```bash
git add tests/fixtures/sis_export_202710.csv src/watt_moodle_mcp/sis_csv.py tests/test_sis_csv.py
git commit -m "feat: SIS CSV parser with row validation" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```


---

### Task 3: Work folder

**Files:**
- Create: `src/watt_moodle_mcp/workdir.py`
- Create: `tests/test_workdir.py`

**Interfaces:**
- Consumes: nothing
- Produces: `Workdir(root: Path)` with `.ensure()`, properties `inbox`, `plans`, `processed`, `failed`, `audit_log` (Path to `logs/audit.jsonl`), `.inbox_file(name: str) -> Path`, `.list_inbox() -> list[InboxEntry]`; `InboxEntry(name, size_bytes, modified)`; `WorkdirError`; `SUBDIRS`

- [ ] **Step 1: Write the failing test**

Create `tests/test_workdir.py` with exactly this content:

```python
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
```

- [ ] **Step 2: Run the test to confirm it fails**

Run: `uv run pytest tests/test_workdir.py -q`
Expected: FAIL with `ModuleNotFoundError` for `watt_moodle_mcp.workdir`

- [ ] **Step 3: Write the implementation**

Create `src/watt_moodle_mcp/workdir.py` with exactly this content:

```python
"""The work folder: inbox/, plans/, processed/, failed/, logs/. Refuses paths outside it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SUBDIRS = ("inbox", "plans", "processed", "failed", "logs")


class WorkdirError(Exception):
    """Bad file name or missing file. Message is safe to show."""


@dataclass(frozen=True)
class InboxEntry:
    name: str
    size_bytes: int
    modified: str  # ISO 8601, UTC


class Workdir:
    def __init__(self, root: Path):
        self.root = Path(root)

    def ensure(self) -> None:
        for sub in SUBDIRS:
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    @property
    def inbox(self) -> Path:
        return self.root / "inbox"

    @property
    def plans(self) -> Path:
        return self.root / "plans"

    @property
    def processed(self) -> Path:
        return self.root / "processed"

    @property
    def failed(self) -> Path:
        return self.root / "failed"

    @property
    def audit_log(self) -> Path:
        return self.root / "logs" / "audit.jsonl"

    def inbox_file(self, name: str) -> Path:
        """Resolve a bare file name inside inbox/. Rejects paths, '..' and missing files."""
        if not name or name in (".", "..") or Path(name).name != name or "/" in name or "\\" in name:
            raise WorkdirError(f"Give just a file name from the inbox (for example sis_export.csv), not a path: {name!r}")
        path = (self.inbox / name).resolve()
        if path.parent != self.inbox.resolve():
            raise WorkdirError(f"{name!r} is not inside the inbox folder")
        if not path.is_file():
            raise WorkdirError(f"{name!r} is not in the inbox. Call list_inbox to see the files that are there.")
        return path

    def list_inbox(self) -> list[InboxEntry]:
        if not self.inbox.exists():
            return []
        entries = []
        for p in sorted(self.inbox.iterdir()):
            if p.is_file() and not p.name.startswith("."):
                st = p.stat()
                modified = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
                entries.append(InboxEntry(p.name, st.st_size, modified))
        return entries
```

- [ ] **Step 4: Run the tests to confirm they pass**

Run: `uv run pytest tests/test_workdir.py -q`
Expected: `9 passed`

- [ ] **Step 5: Commit**

```bash
git add src/watt_moodle_mcp/workdir.py tests/test_workdir.py
git commit -m "feat: work folder with safe inbox lookup" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```


---

### Task 4: Moodle REST client with allowlist

**Files:**
- Create: `src/watt_moodle_mcp/moodle_client.py`
- Create: `tests/test_moodle_client.py`

**Interfaces:**
- Consumes: nothing
- Produces: `ALLOWED_FUNCTIONS`, `WRITE_FUNCTIONS` (frozensets); `MoodleError(message, code='')` with `.code`; `NotAllowedError(MoodleError)`; `MoodleAPI` protocol: `call(function: str, params: Mapping|None=None) -> Any`; `MoodleClient(url, token, *, timeout=30.0, transport=None)` implementing it; `flatten_params(params, prefix='') -> list[tuple[str,str]]`

- [ ] **Step 1: Write the failing test**

Create `tests/test_moodle_client.py` with exactly this content:

```python
import httpx
import pytest

from watt_moodle_mcp.moodle_client import MoodleClient, MoodleError, NotAllowedError, flatten_params


def client(handler):
    return MoodleClient("https://m.example", "SECRET", transport=httpx.MockTransport(handler))


def test_flatten_params():
    assert flatten_params({"courses": [{"fullname": "X", "visible": False}], "n": 2}) == [
        ("courses[0][fullname]", "X"), ("courses[0][visible]", "0"), ("n", "2")]


def test_posts_function_and_token():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = request.content.decode()
        return httpx.Response(200, json={"sitename": "Demo"})

    assert client(handler).call("core_webservice_get_site_info") == {"sitename": "Demo"}
    assert seen["url"] == "https://m.example/webservice/rest/server.php"
    assert "wsfunction=core_webservice_get_site_info" in seen["body"]


def test_allowlist_refuses_without_network():
    def handler(request):
        raise AssertionError("must not be called")

    with pytest.raises(NotAllowedError):
        client(handler).call("core_course_delete_courses")


def test_moodle_exception_mapped_and_token_redacted():
    def handler(request):
        return httpx.Response(200, json={"exception": "x", "errorcode": "invalidtoken",
                                         "message": "bad token SECRET"})

    with pytest.raises(MoodleError) as e:
        client(handler).call("core_webservice_get_site_info")
    assert e.value.code == "invalidtoken"
    assert "config.toml" in str(e.value)
    assert "SECRET" not in str(e.value)


def test_reads_retry_writes_do_not():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        raise httpx.ConnectError("down")

    with pytest.raises(MoodleError, match="reach"):
        client(handler).call("core_course_get_categories")
    assert calls["n"] == 3
    calls["n"] = 0
    with pytest.raises(MoodleError):
        client(handler).call("core_course_create_courses", {"courses": []})
    assert calls["n"] == 1
```

- [ ] **Step 2: Run the test to confirm it fails**

Run: `uv run pytest tests/test_moodle_client.py -q`
Expected: FAIL with `ModuleNotFoundError` for `watt_moodle_mcp.moodle_client`

- [ ] **Step 3: Write the implementation**

Create `src/watt_moodle_mcp/moodle_client.py` with exactly this content:

```python
"""Moodle REST web-service client with a hard-coded function allowlist."""

from __future__ import annotations

from typing import Any, Mapping, Protocol
from urllib.parse import urlencode

import httpx

# Every Moodle function this server may call. Each episode adds to this set (and to the
# Moodle external service). Anything else is refused before any network call.
ALLOWED_FUNCTIONS = frozenset({
    "core_webservice_get_site_info",
    "core_course_get_categories",
    "core_course_create_categories",
    "core_course_get_courses_by_field",
    "core_course_create_courses",
})
WRITE_FUNCTIONS = frozenset({"core_course_create_categories", "core_course_create_courses"})

ERROR_HINTS = {
    "invalidtoken": "Moodle rejected the token. Check moodle_token in config.toml.",
    "accessexception": "The web-service user lacks a permission, or the function is not in the 'Watt MCP' service.",
    "webservicesnotenabled": "Web services are disabled on this Moodle site (Site administration > Advanced features).",
    "servicerequireslogin": "The token's user cannot use the 'Watt MCP' service. Check authorised users.",
    "nopermissions": "The web-service user is missing a Moodle capability for this action.",
}


class MoodleError(Exception):
    """A Moodle or network error. Message is safe to show (token redacted)."""

    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.code = code


class NotAllowedError(MoodleError):
    """The function is not on this server's allowlist (a programming error)."""


class MoodleAPI(Protocol):
    def call(self, function: str, params: Mapping[str, Any] | None = None) -> Any: ...


def flatten_params(params: Mapping[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    """{'courses': [{'fullname': 'X'}]} -> [('courses[0][fullname]', 'X')] (Moodle REST format)."""
    out: list[tuple[str, str]] = []
    for key, value in params.items():
        name = f"{prefix}[{key}]" if prefix else str(key)
        if value is None:
            continue
        if isinstance(value, Mapping):
            out.extend(flatten_params(value, name))
        elif isinstance(value, (list, tuple)):
            out.extend(flatten_params({str(i): v for i, v in enumerate(value)}, name))
        elif isinstance(value, bool):
            out.append((name, "1" if value else "0"))
        else:
            out.append((name, str(value)))
    return out


class MoodleClient:
    def __init__(self, url: str, token: str, *, timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None):
        self._endpoint = url.rstrip("/") + "/webservice/rest/server.php"
        self._token = token
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def _redact(self, text: str) -> str:
        return text.replace(self._token, "***") if self._token else text

    def call(self, function: str, params: Mapping[str, Any] | None = None) -> Any:
        if function not in ALLOWED_FUNCTIONS:
            raise NotAllowedError(f"{function} is not on this server's allowlist", code="notallowed")
        data = [("wstoken", self._token), ("wsfunction", function), ("moodlewsrestformat", "json")]
        data += flatten_params(params or {})
        attempts = 1 if function in WRITE_FUNCTIONS else 3
        last: Exception | None = None
        for _ in range(attempts):
            try:
                resp = self._http.post(
                    self._endpoint,
                    content=urlencode(data),
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                break
            except httpx.TransportError as e:
                last = e
        else:
            raise MoodleError(f"Could not reach Moodle: {self._redact(str(last))}", code="network")

        if resp.status_code >= 400:
            raise MoodleError(f"Moodle returned HTTP {resp.status_code}", code=f"http{resp.status_code}")
        try:
            body = resp.json()
        except ValueError:
            raise MoodleError("Moodle returned something that is not JSON. Is moodle_url correct?", code="badjson") from None
        if isinstance(body, dict) and "exception" in body:
            code = str(body.get("errorcode", ""))
            message = self._redact(str(body.get("message", "")))
            hint = ERROR_HINTS.get(code)
            raise MoodleError(f"{hint} (Moodle: {message})" if hint else f"Moodle error {code}: {message}", code=code)
        return body
```

- [ ] **Step 4: Run the tests to confirm they pass**

Run: `uv run pytest tests/test_moodle_client.py -q`
Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add src/watt_moodle_mcp/moodle_client.py tests/test_moodle_client.py
git commit -m "feat: Moodle REST client with function allowlist and token redaction" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```


---

### Task 5: Plan model, planner and test fakes

**Files:**
- Create: `src/watt_moodle_mcp/plan.py`
- Create: `src/watt_moodle_mcp/planner.py`
- Create: `tests/fake_moodle.py`
- Create: `tests/conftest.py`
- Create: `tests/test_planner.py`

**Interfaces:**
- Consumes: `Config` (Task 1); `parse_sis_csv`, `term_name`, `Rejection` (Task 2); `Workdir` (Task 3); `MoodleAPI`, `ALLOWED_FUNCTIONS`, `MoodleError` (Task 4)
- Produces: `PlannedCategory(idnumber, name, parent_idnumber, status, moodle_id=None)`; `PlannedCourse(line, crn, course_code, idnumber, shortname, fullname, category_idnumber, startdate, enddate, instructor_username, instructor_email, status='ready', moodle_id=None, message='')`; `Plan(plan_id, created_at, source_file, source_sha256, moodle_url, site_name, term_code, term_name, status, categories, courses, rejected)` with `.category(idnumber)` and `.count(status)`; `PlanError`; `sha256_file`, `save_plan(plan, plans_dir) -> Path`, `load_plan(plan_id, plans_dir) -> Plan`; planner: `find_category(moodle, idnumber) -> dict|None`, `find_course_by(moodle, field, value) -> dict|None`, `build_plan(source, moodle, config, *, now=None) -> Plan`, `summarize_plan(plan) -> str`. Test helpers: `FakeMoodle` (attributes `calls`, `categories`, `courses`, `fail_next_batch_create`, `reject_shortnames`, `crash_after_creates`; method `count_calls(function)`) and pytest fixtures `workdir`, `config`, `moodle`, `source`

- [ ] **Step 1: Create the fake Moodle used by all later tests**

Create `tests/fake_moodle.py` with exactly this content:

```python
"""In-memory stand-in for Moodle's web services, for tests."""

from __future__ import annotations

from typing import Any, Mapping

from watt_moodle_mcp.moodle_client import ALLOWED_FUNCTIONS, MoodleError


class FakeMoodle:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.categories: dict[int, dict] = {}
        self.courses: dict[int, dict] = {}
        self._next_id = 100
        self.fail_next_batch_create = False      # first multi-course create raises
        self.reject_shortnames: set[str] = set()  # single creates of these raise
        self.crash_after_creates: int | None = None  # raise after N successful create calls

    def _id(self) -> int:
        self._next_id += 1
        return self._next_id

    def call(self, function: str, params: Mapping[str, Any] | None = None) -> Any:
        assert function in ALLOWED_FUNCTIONS, function
        params = dict(params or {})
        self.calls.append((function, params))
        if function == "core_webservice_get_site_info":
            return {"sitename": "Fake Moodle", "release": "4.5", "username": "watt-mcp-bot"}
        if function == "core_course_get_categories":
            crit = {c["key"]: c["value"] for c in params.get("criteria", [])}
            return [c for c in self.categories.values()
                    if all(str(c.get(k)) == str(v) for k, v in crit.items())]
        if function == "core_course_create_categories":
            out = []
            for c in params["categories"]:
                cid = self._id()
                self.categories[cid] = {"id": cid, "name": c["name"], "idnumber": c.get("idnumber", ""),
                                        "parent": c.get("parent", 0)}
                out.append({"id": cid, "name": c["name"]})
            return out
        if function == "core_course_get_courses_by_field":
            field, value = params["field"], str(params["value"])
            return {"courses": [c for c in self.courses.values() if str(c.get(field)) == value], "warnings": []}
        if function == "core_course_create_courses":
            batch = params["courses"]
            if self.crash_after_creates is not None:
                if self.crash_after_creates == 0:
                    raise RuntimeError("simulated crash")
                self.crash_after_creates -= 1
            if len(batch) > 1 and self.fail_next_batch_create:
                self.fail_next_batch_create = False
                raise MoodleError("Moodle error invalidparameter: batch rejected", code="invalidparameter")
            for c in batch:
                if c["shortname"] in self.reject_shortnames:
                    raise MoodleError(f"Moodle error shortnametaken: {c['shortname']}", code="shortnametaken")
            out = []
            for c in batch:
                cid = self._id()
                self.courses[cid] = {"id": cid, **c, "categoryid": c["categoryid"]}
                out.append({"id": cid, "shortname": c["shortname"]})
            return out
        raise AssertionError(function)

    def count_calls(self, function: str) -> int:
        return sum(1 for f, _ in self.calls if f == function)
```

- [ ] **Step 2: Create the shared fixtures**

Create `tests/conftest.py` with exactly this content:

```python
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
```

- [ ] **Step 3: Write the failing test**

Create `tests/test_planner.py` with exactly this content:

```python
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from watt_moodle_mcp.plan import load_plan, save_plan
from watt_moodle_mcp.planner import build_plan, summarize_plan


def test_plan_from_fixture(source, moodle, config, workdir):
    plan = build_plan(source, moodle, config, now=datetime(2026, 11, 28, tzinfo=timezone.utc))
    assert plan.plan_id.startswith("20261128-000000-")
    assert plan.term_name == "Winter 2027" and plan.site_name == "Fake Moodle"
    assert plan.count("ready") == 32 and len(plan.rejected) == 4
    assert plan.categories[0].idnumber == "202710" and plan.categories[0].parent_idnumber is None
    biol = plan.category("202710.BIOL")
    assert (biol.name, biol.parent_idnumber, biol.status) == ("Biology", "202710", "to_create")
    assert plan.category("202710.CHEM").name == "CHEM"  # no name configured -> code
    first = plan.courses[0]
    assert first.category_idnumber == "202710.BIOL"
    # midnight local time on the start date, using the tz database (not a hard-coded offset)
    assert first.startdate == int(datetime(2027, 1, 11, tzinfo=ZoneInfo("America/Winnipeg")).timestamp())
    assert moodle.count_calls("core_course_create_courses") == 0  # planning never writes


def test_existing_things_detected(source, moodle, config):
    moodle.categories[5] = {"id": 5, "name": "Winter 2027", "idnumber": "202710", "parent": 0}
    moodle.courses[9] = {"id": 9, "idnumber": "10101.202710", "shortname": "10101.202710"}
    plan = build_plan(source, moodle, config)
    assert plan.category("202710").status == "exists" and plan.category("202710").moodle_id == 5
    assert plan.count("already_exists") == 1 and plan.count("ready") == 31


def test_save_load_roundtrip_and_summary(source, moodle, config, workdir):
    plan = build_plan(source, moodle, config)
    save_plan(plan, workdir.plans)
    again = load_plan(plan.plan_id, workdir.plans)
    assert again == plan
    text = summarize_plan(plan)
    assert "32 course(s) ready" in text and "4 row(s) rejected" in text
    assert "line 37" in text and "create_term_shells" in text
```

- [ ] **Step 4: Run the test to confirm it fails**

Run: `uv run pytest tests/test_planner.py -q`
Expected: FAIL with `ModuleNotFoundError` for `watt_moodle_mcp.plan` or `watt_moodle_mcp.planner`

- [ ] **Step 5: Write the implementation**

Create `src/watt_moodle_mcp/plan.py` with exactly this content:

```python
"""The saved plan: what was validated, what exists, what will be created. Stored as JSON."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .sis_csv import Rejection


class PlanError(Exception):
    """A plan cannot be used as asked. Message is safe to show."""


@dataclass
class PlannedCategory:
    idnumber: str
    name: str
    parent_idnumber: str | None  # None = top level
    status: str  # exists | to_create | created
    moodle_id: int | None = None


@dataclass
class PlannedCourse:
    line: int
    crn: str
    course_code: str
    idnumber: str
    shortname: str
    fullname: str
    category_idnumber: str
    startdate: int
    enddate: int
    instructor_username: str
    instructor_email: str
    status: str = "ready"  # ready | created | already_exists | failed
    moodle_id: int | None = None
    message: str = ""


@dataclass
class Plan:
    plan_id: str
    created_at: str
    source_file: str
    source_sha256: str
    moodle_url: str
    site_name: str
    term_code: str
    term_name: str
    status: str  # planned | executing | executed
    categories: list[PlannedCategory] = field(default_factory=list)
    courses: list[PlannedCourse] = field(default_factory=list)
    rejected: list[Rejection] = field(default_factory=list)

    def category(self, idnumber: str) -> PlannedCategory:
        return next(c for c in self.categories if c.idnumber == idnumber)

    def count(self, status: str) -> int:
        return sum(1 for c in self.courses if c.status == status)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_plan(plan: Plan, plans_dir: Path) -> Path:
    plans_dir.mkdir(parents=True, exist_ok=True)
    path = plans_dir / f"{plan.plan_id}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(asdict(plan), indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def load_plan(plan_id: str, plans_dir: Path) -> Plan:
    if not plan_id or Path(plan_id).name != plan_id or "\\" in plan_id:
        raise PlanError(f"Not a valid plan id: {plan_id!r}")
    path = plans_dir / f"{plan_id}.json"
    if not path.is_file():
        raise PlanError(f"No plan named {plan_id}. Call plan_term_shells first.")
    d = json.loads(path.read_text(encoding="utf-8"))
    return Plan(
        **{k: v for k, v in d.items() if k not in ("categories", "courses", "rejected")},
        categories=[PlannedCategory(**c) for c in d["categories"]],
        courses=[PlannedCourse(**c) for c in d["courses"]],
        rejected=[Rejection(**r) for r in d["rejected"]],
    )
```

- [ ] **Step 6: Write the implementation**

Create `src/watt_moodle_mcp/planner.py` with exactly this content:

```python
"""Build a plan from an SIS CSV: validate rows, check Moodle for what already exists."""

from __future__ import annotations

import secrets
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import Config
from .moodle_client import MoodleAPI
from .plan import Plan, PlannedCategory, PlannedCourse, sha256_file
from .sis_csv import parse_sis_csv, term_name


def find_category(moodle: MoodleAPI, idnumber: str) -> dict | None:
    result = moodle.call("core_course_get_categories", {
        "criteria": [{"key": "idnumber", "value": idnumber}], "addsubcategories": 0})
    return result[0] if result else None


def find_course_by(moodle: MoodleAPI, field: str, value: str) -> dict | None:
    result = moodle.call("core_course_get_courses_by_field", {"field": field, "value": value})
    courses = (result or {}).get("courses") or []
    return courses[0] if courses else None


def new_plan_id(now: datetime) -> str:
    return now.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def build_plan(source: Path, moodle: MoodleAPI, config: Config, *, now: datetime | None = None) -> Plan:
    now = now or datetime.now(timezone.utc)
    parsed = parse_sis_csv(source)
    site = moodle.call("core_webservice_get_site_info")
    tz = ZoneInfo(config.timezone)

    plan = Plan(
        plan_id=new_plan_id(now), created_at=now.isoformat(timespec="seconds"),
        source_file=source.name, source_sha256=sha256_file(source),
        moodle_url=config.moodle_url, site_name=str(site.get("sitename", "")),
        term_code=parsed.term_code, term_name=term_name(parsed.term_code),
        status="planned", rejected=list(parsed.rejected),
    )
    if not parsed.valid:
        return plan

    wanted = [PlannedCategory(parsed.term_code, plan.term_name, None, "to_create")]
    for dept in sorted({r.department for r in parsed.valid}):
        wanted.append(PlannedCategory(f"{parsed.term_code}.{dept}",
                                      config.departments.get(dept, dept), parsed.term_code, "to_create"))
    for cat in wanted:
        existing = find_category(moodle, cat.idnumber)
        if existing:
            cat.status, cat.moodle_id = "exists", int(existing["id"])
    plan.categories = wanted

    for row in parsed.valid:
        course = PlannedCourse(
            line=row.line, crn=row.crn, course_code=row.course_code, idnumber=row.idnumber,
            shortname=row.shortname, fullname=row.fullname,
            category_idnumber=f"{row.term_code}.{row.department}",
            startdate=int(datetime.combine(row.start_date, time(0), tz).timestamp()),
            enddate=int(datetime.combine(row.end_date, time(0), tz).timestamp()),
            instructor_username=row.instructor_username, instructor_email=row.instructor_email,
        )
        existing = find_course_by(moodle, "idnumber", row.idnumber)
        if existing:
            course.status, course.moodle_id = "already_exists", int(existing["id"])
            course.message = "A course with this ID number already exists; it will be left alone."
        plan.courses.append(course)
    return plan


def summarize_plan(plan: Plan) -> str:
    ready = plan.count("ready")
    lines = [
        f"Plan {plan.plan_id} for {plan.source_file} ({plan.term_name}) on {plan.site_name or plan.moodle_url}:",
        f"{ready} course(s) ready to create, {plan.count('already_exists')} already exist, "
        f"{len(plan.rejected)} row(s) rejected.",
    ]
    new_cats = [c for c in plan.categories if c.status == "to_create"]
    if new_cats:
        lines.append("Categories to create: " + ", ".join(f"{c.name} ({c.idnumber})" for c in new_cats))
    if plan.rejected:
        lines.append("Rejected rows:")
        lines += [f"- line {r.line} {r.course_code or '(no code)'} CRN {r.crn or '?'}: {r.reason}" for r in plan.rejected]
    if ready:
        lines.append(f"Next step: call create_term_shells with plan_id {plan.plan_id} and dry_run true to preview.")
    else:
        lines.append("Nothing to create.")
    return "\n".join(lines)
```

- [ ] **Step 7: Run the tests to confirm they pass**

Run: `uv run pytest tests/test_planner.py -q`
Expected: `3 passed`

- [ ] **Step 8: Commit**

```bash
git add src/watt_moodle_mcp/plan.py src/watt_moodle_mcp/planner.py tests/fake_moodle.py tests/conftest.py tests/test_planner.py
git commit -m "feat: plan model and planner" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```


---

### Task 6: Executor (dry-run, batches, fallback, resume, audit log)

**Files:**
- Create: `src/watt_moodle_mcp/executor.py`
- Create: `tests/test_executor.py`

**Interfaces:**
- Consumes: `Plan`, `PlannedCourse`, `PlanError`, `save_plan`, `load_plan`, `sha256_file` (Task 5); `find_category`, `find_course_by`, `build_plan` (Task 5); `MoodleAPI`, `MoodleError` (Task 4)
- Produces: `check_runnable(plan, source) -> None`; `describe_dry_run(plan) -> str`; `execute_plan(plan, moodle, *, source: Path|None, plans_dir: Path, audit_log: Path, dry_run: bool=True, batch_size: int=10) -> str`

- [ ] **Step 1: Write the failing test**

Create `tests/test_executor.py` with exactly this content:

```python
import json

import pytest

from watt_moodle_mcp.executor import execute_plan
from watt_moodle_mcp.plan import PlanError, load_plan, save_plan
from watt_moodle_mcp.planner import build_plan


def run(plan, moodle, workdir, source, **kw):
    return execute_plan(plan, moodle, source=source, plans_dir=workdir.plans,
                        audit_log=workdir.audit_log, **kw)


@pytest.fixture
def plan(source, moodle, config, workdir):
    p = build_plan(source, moodle, config)
    save_plan(p, workdir.plans)
    return p


def test_dry_run_changes_nothing(plan, moodle, workdir, source):
    text = run(plan, moodle, workdir, source)
    assert "DRY RUN" in text and "32 hidden course(s)" in text
    assert moodle.count_calls("core_course_create_courses") == 0
    assert not workdir.audit_log.exists()
    assert load_plan(plan.plan_id, workdir.plans).status == "planned"


def test_real_run_creates_categories_then_courses(plan, moodle, workdir, source):
    text = run(plan, moodle, workdir, source, dry_run=False, batch_size=10)
    assert "32 course(s) created" in text
    assert len(moodle.courses) == 32
    assert moodle.count_calls("core_course_create_courses") == 4  # 10+10+10+2
    term = next(c for c in moodle.categories.values() if c["idnumber"] == "202710")
    biol = next(c for c in moodle.categories.values() if c["idnumber"] == "202710.BIOL")
    assert term["parent"] == 0 and biol["parent"] == term["id"] and biol["name"] == "Biology"
    course = next(c for c in moodle.courses.values() if c["idnumber"] == "10101.202710")
    assert course["visible"] == 0 and course["categoryid"] == biol["id"]
    saved = load_plan(plan.plan_id, workdir.plans)
    assert saved.status == "executed" and saved.count("created") == 32
    lines = [json.loads(l) for l in workdir.audit_log.read_text(encoding="utf-8").splitlines()]
    assert all(l["result"] == "ok" for l in lines)


def test_cannot_run_twice(plan, moodle, workdir, source):
    run(plan, moodle, workdir, source, dry_run=False)
    with pytest.raises(PlanError, match="already been run"):
        run(load_plan(plan.plan_id, workdir.plans), moodle, workdir, source, dry_run=False)


def test_changed_source_refused(plan, moodle, workdir, source):
    source.write_text(source.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(PlanError, match="has changed"):
        run(plan, moodle, workdir, source, dry_run=False)


def test_batch_failure_falls_back_to_single(plan, moodle, workdir, source):
    moodle.fail_next_batch_create = True
    moodle.reject_shortnames = {"10101.202710"}
    text = run(plan, moodle, workdir, source, dry_run=False)
    assert "31 course(s) created" in text and "1 failed" in text and "shortnametaken" in text
    assert len(moodle.courses) == 31


def test_crash_then_resume(plan, moodle, workdir, source):
    moodle.crash_after_creates = 1
    with pytest.raises(RuntimeError):
        run(plan, moodle, workdir, source, dry_run=False)
    partial = load_plan(plan.plan_id, workdir.plans)
    assert partial.status == "executing" and partial.count("created") == 10
    moodle.crash_after_creates = None
    text = run(partial, moodle, workdir, source, dry_run=False)
    assert "32 course(s) created" in text  # cumulative across both runs
    assert len(moodle.courses) == 32  # nothing created twice
```

- [ ] **Step 2: Run the test to confirm it fails**

Run: `uv run pytest tests/test_executor.py -q`
Expected: FAIL with `ModuleNotFoundError` for `watt_moodle_mcp.executor`

- [ ] **Step 3: Write the implementation**

Create `src/watt_moodle_mcp/executor.py` with exactly this content:

```python
"""Carry out a saved plan: categories first, then courses in batches. Dry-run by default."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .moodle_client import MoodleAPI, MoodleError
from .plan import Plan, PlanError, PlannedCourse, save_plan, sha256_file
from .planner import find_category, find_course_by


def _audit(log: Path, plan_id: str, function: str, idnumbers: list[str], result: str,
           moodle_ids: list[int] | None = None, message: str = "") -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "plan_id": plan_id,
             "function": function, "idnumbers": idnumbers, "result": result,
             "moodle_ids": moodle_ids or [], "message": message}
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _course_payload(c: PlannedCourse, category_id: int) -> dict:
    return {"fullname": c.fullname, "shortname": c.shortname, "idnumber": c.idnumber,
            "categoryid": category_id, "startdate": c.startdate, "enddate": c.enddate,
            "visible": 0, "format": "topics"}


def check_runnable(plan: Plan, source: Path | None) -> None:
    if plan.status == "executed":
        raise PlanError(f"Plan {plan.plan_id} has already been run. Call verify_term_shells, "
                        "or make a new plan with plan_term_shells.")
    if source is None or not source.is_file():
        raise PlanError(f"The source file {plan.source_file} is no longer in the inbox. "
                        "Put it back, or make a new plan.")
    if sha256_file(source) != plan.source_sha256:
        raise PlanError(f"{plan.source_file} has changed since plan {plan.plan_id} was made. "
                        "Make a new plan with plan_term_shells.")


def describe_dry_run(plan: Plan) -> str:
    cats = [c for c in plan.categories if c.status == "to_create"]
    ready = [c for c in plan.courses if c.status == "ready"]
    lines = [f"DRY RUN for plan {plan.plan_id}: nothing was changed in Moodle.",
             f"Would create {len(cats)} categor{'y' if len(cats) == 1 else 'ies'} and {len(ready)} hidden course(s)."]
    lines += [f"- category {c.name} ({c.idnumber})" for c in cats]
    lines += [f"- course {c.shortname}: {c.fullname} in {c.category_idnumber}" for c in ready]
    lines.append(f"Next step: call create_term_shells with plan_id {plan.plan_id} and dry_run false to create them.")
    return "\n".join(lines)


def execute_plan(plan: Plan, moodle: MoodleAPI, *, source: Path | None, plans_dir: Path,
                 audit_log: Path, dry_run: bool = True, batch_size: int = 10) -> str:
    check_runnable(plan, source)
    if dry_run:
        return describe_dry_run(plan)

    plan.status = "executing"
    save_plan(plan, plans_dir)

    for cat in plan.categories:
        if cat.status != "to_create":
            continue
        existing = find_category(moodle, cat.idnumber)
        if existing:
            cat.status, cat.moodle_id = "exists", int(existing["id"])
            continue
        parent_id = 0 if cat.parent_idnumber is None else plan.category(cat.parent_idnumber).moodle_id
        try:
            [created] = moodle.call("core_course_create_categories", {"categories": [
                {"name": cat.name, "parent": parent_id, "idnumber": cat.idnumber}]})
        except MoodleError as e:
            _audit(audit_log, plan.plan_id, "core_course_create_categories", [cat.idnumber], "error", message=str(e))
            save_plan(plan, plans_dir)
            raise PlanError(f"Could not create category {cat.name} ({cat.idnumber}): {e}. "
                            "No courses were created. Fix the problem and call create_term_shells again.") from None
        cat.status, cat.moodle_id = "created", int(created["id"])
        _audit(audit_log, plan.plan_id, "core_course_create_categories", [cat.idnumber], "ok", [cat.moodle_id])
        save_plan(plan, plans_dir)

    pending = [c for c in plan.courses if c.status == "ready"]
    for start in range(0, len(pending), batch_size):
        batch = []
        for c in pending[start:start + batch_size]:
            existing = find_course_by(moodle, "idnumber", c.idnumber)
            if existing:
                c.status, c.moodle_id = "already_exists", int(existing["id"])
                c.message = "Already existed at run time; left alone."
            else:
                batch.append(c)
        if batch:
            _create_batch(plan, moodle, batch, audit_log)
        save_plan(plan, plans_dir)

    plan.status = "executed"
    save_plan(plan, plans_dir)
    failed = [c for c in plan.courses if c.status == "failed"]
    lines = [f"Plan {plan.plan_id} run complete: {plan.count('created')} course(s) created, "
             f"{plan.count('already_exists')} already existed, {len(failed)} failed."]
    lines += [f"- FAILED {c.shortname} ({c.course_code}): {c.message}" for c in failed]
    lines.append(f"Next step: call verify_term_shells with plan_id {plan.plan_id}.")
    return "\n".join(lines)


def _create_batch(plan: Plan, moodle: MoodleAPI, batch: list[PlannedCourse], audit_log: Path) -> None:
    def payload(c: PlannedCourse) -> dict:
        return _course_payload(c, plan.category(c.category_idnumber).moodle_id)

    ids = [c.idnumber for c in batch]
    try:
        created = moodle.call("core_course_create_courses", {"courses": [payload(c) for c in batch]})
    except MoodleError as e:
        _audit(audit_log, plan.plan_id, "core_course_create_courses", ids, "error", message=str(e))
        if len(batch) == 1:
            batch[0].status, batch[0].message = "failed", str(e)
            return
        for c in batch:  # retry one at a time so one bad row cannot sink the rest
            _create_batch(plan, moodle, [c], audit_log)
        return
    by_short = {row["shortname"]: int(row["id"]) for row in created}
    for c in batch:
        c.status, c.moodle_id = "created", by_short.get(c.shortname)
    _audit(audit_log, plan.plan_id, "core_course_create_courses", ids, "ok", [c.moodle_id for c in batch])
```

- [ ] **Step 4: Run the tests to confirm they pass**

Run: `uv run pytest tests/test_executor.py -q`
Expected: `6 passed`

- [ ] **Step 5: Commit**

```bash
git add src/watt_moodle_mcp/executor.py tests/test_executor.py
git commit -m "feat: executor with dry-run, batch fallback, resume and audit log" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```


---

### Task 7: Verifier and run report

**Files:**
- Create: `src/watt_moodle_mcp/verifier.py`
- Create: `tests/test_verifier.py`

**Interfaces:**
- Consumes: `Plan`, `PlanError` (Task 5); `find_course_by` (Task 5); `Workdir` (Task 3); `execute_plan` (Task 6, in tests)
- Produces: `VerifyResult(passed: bool, summary: str)`; `verify_plan(plan, moodle, workdir) -> VerifyResult` (writes `<plan_id>-report.md` and `.csv`, moves the source CSV to `processed/` or `failed/`)

- [ ] **Step 1: Write the failing test**

Create `tests/test_verifier.py` with exactly this content:

```python
import pytest

from watt_moodle_mcp.executor import execute_plan
from watt_moodle_mcp.plan import PlanError
from watt_moodle_mcp.planner import build_plan
from watt_moodle_mcp.verifier import verify_plan


def executed(source, moodle, config, workdir):
    plan = build_plan(source, moodle, config)
    execute_plan(plan, moodle, source=source, plans_dir=workdir.plans,
                 audit_log=workdir.audit_log, dry_run=False)
    return plan


def test_clean_run_verifies(source, moodle, config, workdir):
    plan = executed(source, moodle, config, workdir)
    result = verify_plan(plan, moodle, workdir)
    assert result.passed
    assert "VERIFIED: 32 of 32" in result.summary
    assert "3 rejected row(s) confirmed absent" in result.summary  # duplicate CRN not separately checked
    assert (workdir.processed / source.name).is_file() and not source.exists()
    report = (workdir.processed / f"{plan.plan_id}-report.md").read_text(encoding="utf-8")
    assert "Théâtre" in report


def test_deleted_course_fails_verify(source, moodle, config, workdir):
    plan = executed(source, moodle, config, workdir)
    victim = next(k for k, c in moodle.courses.items() if c["idnumber"] == "10101.202710")
    del moodle.courses[victim]
    result = verify_plan(plan, moodle, workdir)
    assert not result.passed and "missing in Moodle" in result.summary
    assert (workdir.failed / source.name).is_file()


def test_visible_course_flagged(source, moodle, config, workdir):
    plan = executed(source, moodle, config, workdir)
    next(iter(moodle.courses.values()))["visible"] = 1
    assert "expected hidden" in verify_plan(plan, moodle, workdir).summary


def test_must_run_first(source, moodle, config, workdir):
    plan = build_plan(source, moodle, config)
    with pytest.raises(PlanError, match="not been run"):
        verify_plan(plan, moodle, workdir)


def test_rerun_is_all_already_exists(source, moodle, config, workdir):
    first = executed(source, moodle, config, workdir)
    verify_plan(first, moodle, workdir)
    (workdir.inbox / source.name).write_bytes((workdir.processed / source.name).read_bytes())
    second = build_plan(workdir.inbox / source.name, moodle, config)
    assert second.count("already_exists") == 32 and second.count("ready") == 0
```

- [ ] **Step 2: Run the test to confirm it fails**

Run: `uv run pytest tests/test_verifier.py -q`
Expected: FAIL with `ModuleNotFoundError` for `watt_moodle_mcp.verifier`

- [ ] **Step 3: Write the implementation**

Create `src/watt_moodle_mcp/verifier.py` with exactly this content:

```python
"""Independently re-read Moodle, write the run report, file the source CSV."""

from __future__ import annotations

import csv
import io
import shutil
from dataclasses import dataclass

from .moodle_client import MoodleAPI
from .plan import Plan, PlanError
from .planner import find_course_by
from .workdir import Workdir


@dataclass
class VerifyResult:
    passed: bool
    summary: str


def _check_course(plan: Plan, c, found: dict | None) -> str:
    if not found:
        return "missing in Moodle"
    expected_cat = plan.category(c.category_idnumber).moodle_id
    problems = []
    if found.get("shortname") != c.shortname:
        problems.append(f"shortname is {found.get('shortname')}")
    if int(found.get("visible", 1)) != 0:
        problems.append("course is visible (expected hidden)")
    if int(found.get("categoryid", -1)) != expected_cat:
        problems.append(f"category id is {found.get('categoryid')} (expected {expected_cat})")
    if int(found.get("startdate", 0)) != c.startdate or int(found.get("enddate", 0)) != c.enddate:
        problems.append("start/end dates differ from the plan")
    return "; ".join(problems)


def verify_plan(plan: Plan, moodle: MoodleAPI, workdir: Workdir) -> VerifyResult:
    if plan.status != "executed":
        raise PlanError(f"Plan {plan.plan_id} has not been run yet. Call create_term_shells "
                        "with dry_run false first.")

    rows: list[tuple[str, str, str, str]] = []  # (outcome, shortname/crn, course_code, detail)
    ok = bad = 0
    for c in plan.courses:
        problem = _check_course(plan, c, find_course_by(moodle, "idnumber", c.idnumber))
        if problem:
            bad += 1
            rows.append(("PROBLEM", c.shortname, c.course_code, problem))
        else:
            ok += 1
            rows.append(("OK", c.shortname, c.course_code, f"{c.status.replace('_', ' ')}: {c.fullname}"))

    planned_ids = {c.idnumber for c in plan.courses}
    absent_ok = 0
    for r in plan.rejected:
        idnumber = f"{r.crn}.{plan.term_code}" if r.crn else ""
        if not idnumber or idnumber in planned_ids:
            rows.append(("REJECTED", r.crn or "?", r.course_code, f"{r.reason} (absence not separately checked)"))
            continue
        if find_course_by(moodle, "idnumber", idnumber):
            bad += 1
            rows.append(("PROBLEM", idnumber, r.course_code, f"rejected row exists in Moodle ({r.reason})"))
        else:
            absent_ok += 1
            rows.append(("REJECTED", idnumber, r.course_code, f"{r.reason}; confirmed not in Moodle"))

    passed = bad == 0
    dest = workdir.processed if passed else workdir.failed
    dest.mkdir(parents=True, exist_ok=True)
    verdict = "VERIFIED" if passed else "PROBLEMS FOUND"
    headline = (f"{verdict}: {ok} of {len(plan.courses)} planned course(s) present and correct, "
                f"{absent_ok} rejected row(s) confirmed absent, {bad} problem(s).")

    md = [f"# Run report: {plan.source_file}", "",
          f"- Plan: {plan.plan_id}", f"- Moodle: {plan.site_name} ({plan.moodle_url})",
          f"- Term: {plan.term_name} ({plan.term_code})", f"- Result: **{headline}**", "",
          "| Outcome | Course | Code | Detail |", "|---|---|---|---|"]
    md += [f"| {o} | {s} | {cc} | {d.replace('|', '/')} |" for o, s, cc, d in rows]
    (dest / f"{plan.plan_id}-report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["outcome", "course", "course_code", "detail"])
    w.writerows(rows)
    (dest / f"{plan.plan_id}-report.csv").write_text(buf.getvalue(), encoding="utf-8")

    src = workdir.inbox / plan.source_file
    if src.is_file():
        shutil.move(str(src), str(dest / plan.source_file))

    where = "processed" if passed else "failed"
    lines = [headline, f"Report and source file saved in the {where} folder as {plan.plan_id}-report.md/.csv."]
    lines += [f"- {s} ({cc}): {d}" for o, s, cc, d in rows if o == "PROBLEM"]
    return VerifyResult(passed, "\n".join(lines))
```

- [ ] **Step 4: Run the tests to confirm they pass**

Run: `uv run pytest tests/test_verifier.py -q`
Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add src/watt_moodle_mcp/verifier.py tests/test_verifier.py
git commit -m "feat: independent verify with run report" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```


---

### Task 8: Tools, MCP server and CLI

**Files:**
- Create: `src/watt_moodle_mcp/tools.py`
- Create: `src/watt_moodle_mcp/server.py`
- Create: `src/watt_moodle_mcp/__main__.py`
- Create: `tests/test_tools_and_server.py`

**Interfaces:**
- Consumes: everything from Tasks 1-7
- Produces: `Tools(config, moodle)` with methods `get_site_info()`, `find_course(query)`, `list_inbox()`, `plan_term_shells(file)`, `create_term_shells(plan_id, dry_run=True)`, `verify_term_shells(plan_id)`, all returning `str`; `build_server(tools) -> MCPServer`; `main(argv=None) -> int` (commands `serve` (default) and `init`, option `--workdir`)

- [ ] **Step 1: Write the failing test**

Create `tests/test_tools_and_server.py` with exactly this content:

```python
import asyncio
import re

from watt_moodle_mcp.__main__ import main
from watt_moodle_mcp.server import build_server
from watt_moodle_mcp.tools import Tools


def test_full_workflow_through_tools(config, moodle, workdir, source):
    t = Tools(config, moodle)
    assert "Fake Moodle" in t.get_site_info()
    assert source.name in t.list_inbox()
    planned = t.plan_term_shells(source.name)
    plan_id = re.search(r"Plan (\S+) for", planned).group(1)
    assert "32 course(s) ready" in planned
    assert "DRY RUN" in t.create_term_shells(plan_id)
    assert "32 course(s) created" in t.create_term_shells(plan_id, dry_run=False)
    assert "VERIFIED: 32 of 32" in t.verify_term_shells(plan_id)
    assert "hidden" in t.find_course("10101.202710")


def test_errors_are_text_not_exceptions(config, moodle):
    t = Tools(config, moodle)
    assert t.plan_term_shells("../config.toml").startswith("ERROR:")
    assert t.create_term_shells("nope").startswith("ERROR: No plan named nope")
    assert t.find_course("10101").startswith("ERROR:")


def test_server_exposes_exactly_six_tools(config, moodle):
    server = build_server(Tools(config, moodle))
    names = sorted(tool.name for tool in asyncio.run(server.list_tools()))
    assert names == sorted(["get_site_info", "find_course", "list_inbox", "plan_term_shells",
                            "create_term_shells", "verify_term_shells"])


def test_init_creates_workdir_and_config(tmp_path, capsys):
    assert main(["init", "--workdir", str(tmp_path / "w")]) == 0
    assert (tmp_path / "w" / "inbox").is_dir()
    assert "moodle_token" in (tmp_path / "w" / "config.toml").read_text(encoding="utf-8")
    assert main(["init", "--workdir", str(tmp_path / "w")]) == 0
    assert "left unchanged" in capsys.readouterr().out
```

- [ ] **Step 2: Run the test to confirm it fails**

Run: `uv run pytest -q`
Expected: FAIL with `ModuleNotFoundError` for `watt_moodle_mcp.tools`

- [ ] **Step 3: Write the implementation**

Create `src/watt_moodle_mcp/tools.py` with exactly this content:

```python
"""The six tool behaviours as plain methods returning text (easy to test, easy for a 9B model to read)."""

from __future__ import annotations

from .config import Config
from .executor import execute_plan
from .moodle_client import MoodleAPI, MoodleError
from .plan import PlanError, load_plan, save_plan
from .planner import build_plan, find_course_by, summarize_plan
from .sis_csv import CsvFileError
from .verifier import verify_plan
from .workdir import Workdir, WorkdirError

KNOWN_ERRORS = (MoodleError, PlanError, WorkdirError, CsvFileError)


def _safe(fn):
    def wrapper(*args, **kwargs) -> str:
        try:
            return fn(*args, **kwargs)
        except KNOWN_ERRORS as e:
            return f"ERROR: {e}"
        except Exception as e:  # last resort: never leak a stack trace to the model
            return f"ERROR: unexpected {type(e).__name__}: {e}. The plan file keeps progress; it is safe to retry."
    wrapper.__name__ = fn.__name__
    return wrapper


class Tools:
    def __init__(self, config: Config, moodle: MoodleAPI):
        self.config = config
        self.moodle = moodle
        self.workdir = Workdir(config.workdir)
        self.workdir.ensure()

    @_safe
    def get_site_info(self) -> str:
        s = self.moodle.call("core_webservice_get_site_info")
        return (f"Connected to {s.get('sitename', '?')} (Moodle {s.get('release', '?')}) "
                f"as {s.get('username', '?')}.")

    @_safe
    def find_course(self, query: str) -> str:
        q = query.strip()
        if q.isdigit():
            return "ERROR: give the CRN with its term, like 10101.202710."
        for field in ("idnumber", "shortname"):
            c = find_course_by(self.moodle, field, q)
            if c:
                vis = "visible" if int(c.get("visible", 0)) else "hidden"
                return (f"Found: {c.get('shortname')} | {c.get('fullname', '')} | id {c.get('id')} | "
                        f"category {c.get('categoryid')} | {vis}.")
        return f"No course with ID number or short name {q}."

    @_safe
    def list_inbox(self) -> str:
        entries = self.workdir.list_inbox()
        if not entries:
            return f"The inbox is empty ({self.workdir.inbox}). Drop an SIS CSV there first."
        lines = [f"{len(entries)} file(s) in the inbox:"]
        lines += [f"- {e.name} ({e.size_bytes} bytes, modified {e.modified})" for e in entries]
        lines.append("Next step: call plan_term_shells with the file name.")
        return "\n".join(lines)

    @_safe
    def plan_term_shells(self, file: str) -> str:
        source = self.workdir.inbox_file(file)
        plan = build_plan(source, self.moodle, self.config)
        save_plan(plan, self.workdir.plans)
        return summarize_plan(plan)

    @_safe
    def create_term_shells(self, plan_id: str, dry_run: bool = True) -> str:
        plan = load_plan(plan_id, self.workdir.plans)
        source = self.workdir.inbox / plan.source_file
        return execute_plan(plan, self.moodle, source=source, plans_dir=self.workdir.plans,
                            audit_log=self.workdir.audit_log, dry_run=dry_run,
                            batch_size=self.config.batch_size)

    @_safe
    def verify_term_shells(self, plan_id: str) -> str:
        plan = load_plan(plan_id, self.workdir.plans)
        return verify_plan(plan, self.moodle, self.workdir).summary
```

- [ ] **Step 4: Write the implementation**

Create `src/watt_moodle_mcp/server.py` with exactly this content:

```python
"""Register the six tools with the MCP server (stdio)."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import __version__
from .tools import Tools

INSTRUCTIONS = (
    "Tools for Moodle term setup. Workflow: list_inbox -> plan_term_shells -> "
    "create_term_shells (dry_run true, then false) -> verify_term_shells. "
    "Always repeat tool results to the user exactly; never invent numbers."
)


def build_server(tools: Tools) -> MCPServer:
    server = MCPServer(name="watt-moodle-mcp", version=__version__, instructions=INSTRUCTIONS)

    @server.tool()
    def get_site_info() -> str:
        """Check the Moodle connection. Returns site name, Moodle version and the web-service user."""
        return tools.get_site_info()

    @server.tool()
    def find_course(query: str) -> str:
        """Look up one course by ID number or short name, e.g. 10101.202710. Read only."""
        return tools.find_course(query)

    @server.tool()
    def list_inbox() -> str:
        """List the CSV files waiting in the inbox folder."""
        return tools.list_inbox()

    @server.tool()
    def plan_term_shells(file: str) -> str:
        """Validate an SIS CSV from the inbox and save a plan. Changes nothing in Moodle. file = file name only."""
        return tools.plan_term_shells(file)

    @server.tool()
    def create_term_shells(plan_id: str, dry_run: bool = True) -> str:
        """Create the categories and hidden courses in a saved plan. Use dry_run true first to preview."""
        return tools.create_term_shells(plan_id, dry_run)

    @server.tool()
    def verify_term_shells(plan_id: str) -> str:
        """Check Moodle against a plan that was run, write the report, and file the CSV."""
        return tools.verify_term_shells(plan_id)

    return server
```

- [ ] **Step 5: Write the implementation**

Create `src/watt_moodle_mcp/__main__.py` with exactly this content:

```python
"""Entry point: `watt-moodle-mcp` runs the MCP server; `watt-moodle-mcp init` creates the work folder."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import CONFIG_TEMPLATE, ConfigError, default_workdir, load_config
from .workdir import Workdir


def init(workdir: Path) -> int:
    wd = Workdir(workdir)
    wd.ensure()
    cfg = workdir / "config.toml"
    if cfg.exists():
        print(f"Work folder ready: {workdir} (config.toml already exists, left unchanged)")
    else:
        cfg.write_text(CONFIG_TEMPLATE, encoding="utf-8")
        print(f"Work folder created: {workdir}\nNow edit {cfg} and set moodle_url and moodle_token.")
    return 0


def serve(workdir: Path) -> int:
    from .moodle_client import MoodleClient
    from .server import build_server
    from .tools import Tools

    try:
        config = load_config(workdir)
    except ConfigError as e:
        print(f"watt-moodle-mcp: {e}", file=sys.stderr)
        return 2
    client = MoodleClient(config.moodle_url, config.moodle_token)
    build_server(Tools(config, client)).run("stdio")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="watt-moodle-mcp")
    parser.add_argument("command", nargs="?", choices=["serve", "init"], default="serve")
    parser.add_argument("--workdir", type=Path, default=None,
                        help="Work folder (default: $WATT_MOODLE_WORKDIR or ~/watt-moodle)")
    args = parser.parse_args(argv)
    workdir = args.workdir or default_workdir()
    return init(workdir) if args.command == "init" else serve(workdir)


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 6: Run the tests to confirm they pass**

Run: `uv run pytest -q`
Expected: `44 passed` (the whole suite)

- [ ] **Step 7: Commit**

```bash
git add src/watt_moodle_mcp/tools.py src/watt_moodle_mcp/server.py src/watt_moodle_mcp/__main__.py tests/test_tools_and_server.py
git commit -m "feat: six MCP tools, stdio server and init command" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
```

- [ ] **Step 8a (after the commit): Smoke-test over real stdio, the way LM Studio connects**

Create `/tmp/smoke_client.py` (outside the repo, do not commit):

```python
import asyncio, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command=sys.executable,
        args=["-m", "watt_moodle_mcp", "--workdir", "/tmp/smoke"], env={"PYTHONPATH": "src"})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            init = await s.initialize()
            print("server:", init.server_info.name, init.server_info.version)
            for t in (await s.list_tools()).tools:
                print("-", t.name)
            print((await s.call_tool("list_inbox", {})).content[0].text)
asyncio.run(main())
```

Run:
```bash
mkdir -p /tmp/smoke && printf 'moodle_url = "https://m.example"\nmoodle_token = "x"\n' > /tmp/smoke/config.toml
uv run python /tmp/smoke_client.py
```
Expected: `server: watt-moodle-mcp 0.1.0`, the 6 tool names, then `The inbox is empty (/tmp/smoke/inbox). Drop an SIS CSV there first.`


---

### Task 9: Moodle setup script and release docs

**Files:**
- Create: `scripts/moodle_setup.php`, `docs/moodle-setup.md`, `README.md`, `LICENSE`, `CHANGELOG.md`

**Interfaces:**
- Consumes: the allowlist and capability list (must match `ALLOWED_FUNCTIONS` in `moodle_client.py`, and spec section 8 plus amendment 3)
- Produces: release docs; tag `v0.1.0-ep1`

Note: `moodle_setup.php` passed `php -l` but **cannot be run until Moodle is installed**. Task 10 runs it for real. Treat any Moodle API error there as expected discovery work, not a plan failure.

- [ ] **Step 1: Create scripts/moodle_setup.php**

Create `scripts/moodle_setup.php` with exactly this content:

```php
<?php
// watt-moodle-mcp: one-shot Moodle web-service setup (the scripted alternative to the admin UI).
// Creates or updates, idempotently: web services + REST on, user watt-mcp-bot, role "Watt MCP",
// external service "Watt MCP" with exactly the allowlisted functions, and a token (printed).
//
// Usage (run as the web-server user, from anywhere):
//   sudo -u www-data php /path/to/moodle_setup.php --moodle-root=/var/www/moodle
// --moodle-root is the folder that contains Moodle's config.php.

define('CLI_SCRIPT', true);

$opts = getopt('', ['moodle-root:']);
if (empty($opts['moodle-root']) || !is_file($opts['moodle-root'] . '/config.php')) {
    fwrite(STDERR, "Usage: php moodle_setup.php --moodle-root=/path/containing/config.php\n");
    exit(2);
}
require($opts['moodle-root'] . '/config.php');
require_once($CFG->dirroot . '/user/lib.php');
require_once($CFG->dirroot . '/webservice/lib.php');

const WATT_USERNAME = 'watt-mcp-bot';
const WATT_ROLE = 'wattmcp';
const WATT_SERVICE = 'watt_mcp';
const WATT_FUNCTIONS = [  // keep in sync with ALLOWED_FUNCTIONS in moodle_client.py
    'core_webservice_get_site_info',
    'core_course_get_categories',
    'core_course_create_categories',
    'core_course_get_courses_by_field',
    'core_course_create_courses',
];
const WATT_CAPABILITIES = [
    'webservice/rest:use',
    'moodle/course:create',
    'moodle/course:view',
    'moodle/course:viewhiddencourses',
    'moodle/course:visibility',
    'moodle/category:manage',
    'moodle/category:viewhiddencategories',
];

$syscontext = context_system::instance();

// 1. Web services and the REST protocol.
set_config('enablewebservices', 1);
$protocols = array_filter(explode(',', (string) get_config('core', 'webserviceprotocols')));
if (!in_array('rest', $protocols)) {
    $protocols[] = 'rest';
    set_config('webserviceprotocols', implode(',', $protocols));
}
echo "Web services and REST: enabled\n";

// 2. The web-service user.
$user = $DB->get_record('user', ['username' => WATT_USERNAME, 'deleted' => 0]);
if (!$user) {
    $userid = user_create_user((object) [
        'username' => WATT_USERNAME,
        'auth' => 'manual',
        'password' => random_string(24) . 'Aa1!',
        'firstname' => 'Watt',
        'lastname' => 'MCP Bot',
        'email' => 'watt-mcp-bot@example.invalid',
        'confirmed' => 1,
        'mnethostid' => $CFG->mnet_localhost_id,
    ], true, false);
    $user = $DB->get_record('user', ['id' => $userid], '*', MUST_EXIST);
    echo "User " . WATT_USERNAME . ": created (id {$user->id})\n";
} else {
    echo "User " . WATT_USERNAME . ": exists (id {$user->id})\n";
}

// 3. The role, at system level, with only the capabilities this server needs.
$roleid = $DB->get_field('role', 'id', ['shortname' => WATT_ROLE]);
if (!$roleid) {
    $roleid = create_role('Watt MCP', WATT_ROLE, 'Web-service role for watt-moodle-mcp.');
    echo "Role Watt MCP: created\n";
}
set_role_contextlevels($roleid, [CONTEXT_SYSTEM]);
foreach (WATT_CAPABILITIES as $cap) {
    assign_capability($cap, CAP_ALLOW, $roleid, $syscontext->id, true);
}
if (!user_has_role_assignment($user->id, $roleid, $syscontext->id)) {
    role_assign($roleid, $user->id, $syscontext->id);
}
$syscontext->mark_dirty();
echo "Role Watt MCP: " . count(WATT_CAPABILITIES) . " capabilities, assigned to " . WATT_USERNAME . "\n";

// 4. The external service with exactly the allowlisted functions, authorised users only.
$wsman = new webservice();
$service = $DB->get_record('external_services', ['shortname' => WATT_SERVICE]);
if (!$service) {
    $serviceid = $wsman->add_external_service((object) [
        'name' => 'Watt MCP', 'shortname' => WATT_SERVICE, 'enabled' => 1,
        'restrictedusers' => 1, 'downloadfiles' => 0, 'uploadfiles' => 0,
    ]);
    $service = $DB->get_record('external_services', ['id' => $serviceid], '*', MUST_EXIST);
    echo "Service Watt MCP: created\n";
}
foreach (WATT_FUNCTIONS as $fn) {
    if (!$wsman->service_function_exists($fn, $service->id)) {
        $wsman->add_external_function_to_service($fn, $service->id);
    }
}
if (!$DB->record_exists('external_services_users', ['externalserviceid' => $service->id, 'userid' => $user->id])) {
    $wsman->add_ws_authorised_user((object) ['externalserviceid' => $service->id, 'userid' => $user->id]);
}
echo "Service Watt MCP: " . count(WATT_FUNCTIONS) . " functions, authorised user " . WATT_USERNAME . "\n";

// 5. The token (reuse an existing one).
$token = $DB->get_field('external_tokens', 'token',
    ['userid' => $user->id, 'externalserviceid' => $service->id, 'tokentype' => EXTERNAL_TOKEN_PERMANENT]);
if (!$token) {
    if (class_exists('\core_external\util')) {
        $token = \core_external\util::generate_token(EXTERNAL_TOKEN_PERMANENT, $service, $user->id, $syscontext, 0, '', 'watt-moodle-mcp');
    } else {
        $token = external_generate_token(EXTERNAL_TOKEN_PERMANENT, $service, $user->id, $syscontext);
    }
    echo "Token: created\n";
}
echo "\nPut this in config.toml as moodle_token (keep it private):\n{$token}\n";
```

- [ ] **Step 2: Create docs/moodle-setup.md**

Create `docs/moodle-setup.md` with exactly this content:

```markdown
# Moodle setup by hand (Episode 1)

These steps do the same as `scripts/moodle_setup.php`. Paths are for Moodle 4.x and 5.x and may be worded slightly differently on your version.

1. **Enable web services:** Site administration > General > Advanced features > Enable web services. Save.
2. **Enable REST:** Site administration > Server > Web services > Manage protocols > enable REST.
3. **Create the user:** Site administration > Users > Add a new user. Username `watt-mcp-bot`, authentication Manual, any strong password.
4. **Create the role:** Site administration > Users > Permissions > Define roles > Add a new role. Name `Watt MCP`, short name `wattmcp`, context type System. Allow exactly:
   `webservice/rest:use`, `moodle/course:create`, `moodle/course:view`, `moodle/course:viewhiddencourses`,
   `moodle/course:visibility`, `moodle/category:manage`, `moodle/category:viewhiddencategories`.
5. **Assign the role:** Site administration > Users > Permissions > Assign system roles > Watt MCP > add `watt-mcp-bot`.
6. **Create the service:** Site administration > Server > Web services > External services > Add. Name `Watt MCP`, short name `watt_mcp`, Enabled, **Authorised users only**. Then use Functions > Add functions:
   `core_webservice_get_site_info`, `core_course_get_categories`, `core_course_create_categories`,
   `core_course_get_courses_by_field`, `core_course_create_courses`.
7. **Authorise the user:** in the service's row, open Authorised users and add `watt-mcp-bot`.
8. **Create the token:** Site administration > Server > Web services > Manage tokens > Create token. User `watt-mcp-bot`, service `Watt MCP`. Copy the token into `config.toml`.
```

- [ ] **Step 3: Create README.md**

Replace the Task 1 stub: overwrite `README.md` with exactly this content:

````markdown
# watt-moodle-mcp

An open-source [MCP](https://modelcontextprotocol.io) server that lets an AI model, including a **local** model in LM Studio, do Moodle admin work **safely**. It grows one admin workflow per episode of the Watt Engineworks YouTube series.

**Episode 1:** turn an SIS export CSV into verified, hidden course shells, organized in term and department categories.

## Safety by design

- **Plan, then do, then verify.** Nothing is created until a validated plan exists. Every run can be previewed with `dry_run`, and the result is verified by re-reading Moodle.
- **Hard allowlist.** The server can call only the Moodle functions listed in `moodle_client.py`. It has no delete function and no "call anything" tool.
- **The model never touches your data.** CSVs are read by the server from an inbox folder, not retyped by the model.
- **Audit log.** Every Moodle write is logged in `logs/audit.jsonl`. The token is never logged.

## Install

Needs [uv](https://docs.astral.sh/uv/). Create your work folder (Windows example):

```powershell
uvx --from git+https://github.com/wattengineworks/watt-moodle-mcp@v0.1.0-ep1 watt-moodle-mcp init --workdir C:\Users\YOU\watt-moodle
```

Edit `C:\Users\YOU\watt-moodle\config.toml` and set `moodle_url`, `moodle_token` and `timezone`.

## Connect to LM Studio

In LM Studio, open the Program tab and edit `mcp.json`:

```json
{
  "mcpServers": {
    "watt-moodle": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/wattengineworks/watt-moodle-mcp@v0.1.0-ep1", "watt-moodle-mcp"],
      "env": { "WATT_MOODLE_WORKDIR": "C:\\Users\\YOU\\watt-moodle" }
    }
  }
}
```

## Moodle setup

You need a web-service user, a role, an external service and a token.

- **By hand:** follow the episode, or the steps in `docs/moodle-setup.md`.
- **Scripted:** on the Moodle server, as the web-server user:
  `sudo -u www-data php scripts/moodle_setup.php --moodle-root=/var/www/moodle`.
  It prints the token.

## The Episode 1 workflow

1. Drop the SIS CSV in `inbox\`.
2. Ask the model: *"Plan the new term from the file in my inbox."* This calls `plan_term_shells`.
3. *"Show me a dry run."* Then *"Create them."* This calls `create_term_shells`.
4. *"Verify."* This calls `verify_term_shells`, writes a report, and moves the CSV to `processed\`.

CSV columns: `term_code,crn,subject,course_number,section,course_code,title,instructor_username,instructor_email,start_date,end_date,department` (UTF-8, dates YYYY-MM-DD).

## Development

```bash
uv sync
uv run pytest
```

## Credits

The check-before-create idea was inspired by [sernobre-moodle-mcp](https://github.com/sernobre/moodle-mcp-sernobre) (MIT). All code here is original.

MIT License. Watt Engineworks.
````

- [ ] **Step 4: Create LICENSE**

Create `LICENSE` with exactly this content:

```text
MIT License

Copyright (c) 2026 Watt Engineworks

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

- [ ] **Step 5: Create CHANGELOG.md**

Create `CHANGELOG.md` with exactly this content:

```markdown
# Changelog

## v0.1.0-ep1 (Episode 1: new-term course shells)

- Tools: get_site_info, find_course, list_inbox, plan_term_shells, create_term_shells, verify_term_shells.
- Moodle functions allowlisted: core_webservice_get_site_info, core_course_get_categories,
  core_course_create_categories, core_course_get_courses_by_field, core_course_create_courses.
- Moodle capabilities needed: webservice/rest:use, moodle/course:create, moodle/course:view,
  moodle/course:viewhiddencourses, moodle/course:visibility, moodle/category:manage,
  moodle/category:viewhiddencategories.
```

- [ ] **Step 6: Check the PHP syntax (if PHP is installed) and run the suite**

Run: `php -l scripts/moodle_setup.php; uv run pytest -q`
Expected: `No syntax errors detected` (or `php: command not found`, which is fine) and `44 passed`

- [ ] **Step 7: Commit and tag**

```bash
git add scripts docs/moodle-setup.md README.md LICENSE CHANGELOG.md
git commit -m "docs: Moodle setup script, README, license, changelog" -m "Co-Authored-By: Claude <noreply@anthropic.com>"
git tag v0.1.0-ep1
```


---

### Task 10: End-to-end on the VPS Moodle (go/no-go before recording)

**Blocked until:** Moodle is installed on the VPS and reachable from Samson over Tailscale (separate build-list item). Do this **with Glenn, one step at a time**: he runs each command and pastes the result. Every command must use full real paths on his machine (home PC user folder `C:\Users\glenn`).

**Files:** none new. Fix-ups go in their own commits with `fix:` messages, and any change to function or capability lists is mirrored in `moodle_client.py`, `moodle_setup.php`, `docs/moodle-setup.md`, `CHANGELOG.md` and the spec.

- [ ] **Step 1:** Run `scripts/moodle_setup.php` on the VPS as the web-server user with `--moodle-root` set to the folder containing Moodle's `config.php`. Expected: 5 status lines plus a token. Record the Moodle version (`Site administration > Notifications` or `php admin/cli/cfg.php --name=release`) in the bill of materials.
- [ ] **Step 2:** On Samson, run `uvx --from <local repo path or git URL> watt-moodle-mcp init --workdir C:\Users\glenn\moodle-series\work`, then put `moodle_url`, `moodle_token` and `timezone = "America/Winnipeg"` in `C:\Users\glenn\moodle-series\work\config.toml` (give Glenn a ready `notepad` command).
- [ ] **Step 3:** Add the server to LM Studio's `mcp.json` with `WATT_MOODLE_WORKDIR` = `C:\Users\glenn\moodle-series\work`. In LM Studio, ask the model to "check the Moodle connection". Expected: the `get_site_info` text with the real site name.
- [ ] **Step 4:** Copy `C:\Users\glenn\moodle-series\data\sis_export_202710.csv` into the work folder's `inbox`, then run the full workflow by chat: plan, dry run, create, verify. Expected: the success criteria in spec section 2 (32 ready, 4 rejected; verify `VERIFIED: 32 of 32 ... 3 rejected row(s) confirmed absent, 0 problem(s)`).
- [ ] **Step 5:** Copy the CSV into `inbox` again and re-plan. Expected: `0 course(s) ready to create, 32 already exist`.
- [ ] **Step 6:** In Moodle, check by eye: the "Winter 2027" category with department subcategories, hidden courses, and correct dates on two sample courses.
- [ ] **Step 7:** Record every discrepancy (missing capability, different function behaviour, timezone issue) in the spec's open items, fix it test-first, and re-tag (`v0.1.0-ep1` moves only before publishing).


---

### Task 11: Publish to GitHub (needs Glenn)

**Blocked until:** Glenn has created the GitHub organization `wattengineworks`.

- [ ] **Step 1:** Glenn creates an empty public repo `wattengineworks/watt-moodle-mcp` (no README, no license, since the repo already has them).
- [ ] **Step 2:** Attach the repo to the session with push access (`add_repo`, owner `wattengineworks`, repo `watt-moodle-mcp`, access `push`), then `git remote add origin https://github.com/wattengineworks/watt-moodle-mcp.git && git push -u origin HEAD:main && git push origin v0.1.0-ep1`.
- [ ] **Step 3:** Confirm a clean install from GitHub works on Samson: `uvx --from git+https://github.com/wattengineworks/watt-moodle-mcp@v0.1.0-ep1 watt-moodle-mcp init --workdir C:\Users\glenn\watt-moodle-test`. Expected: "Work folder created".

