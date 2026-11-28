# watt-moodle-mcp — Episode 1 design: new-term course shells

- Date: 2026-11-28
- Status: approved in brainstorming, awaiting written-spec review
- Repo: `wattengineworks/watt-moodle-mcp` (public, MIT). The GitHub org still has to be created.
- Release tag for this episode: `v0.1.0-ep1`

## 1. Purpose

An open-source MCP server, written fresh, that lets a **local** model (LM Studio running Qwen3.5 9B or Qwen3.6 35B-A3B) do Moodle admin work safely. It grows by one admin workflow per episode of the YouTube series. Episode 1 turns an SIS export CSV into verified, hidden course shells, organized in term and department categories.

Positioning (decision C): built for the demo first, with these from day one:
- dry-run by default
- an audit log
- a hard allowlist of Moodle functions
- no raw "call any function" tool

Production polish grows over later episodes.

Non-goals for Episode 1:
- enrolling instructors or students
- content
- cross-listing
- a Moodle plugin
- pasting CSV text into the chat
- any write other than creating categories and courses

## 2. Success criteria (the on-camera finish)

Using `sis_export_202710.csv` (36 rows, 4 deliberate flaws):
1. The plan reports **32 ready and 4 rejected**, each with a plain-language reason. `Théâtre & Performance` (ENGL-3030-A01) is intact.
2. The dry-run lists the categories and 32 courses it would create, and creates nothing.
3. The real run creates the term category, the department categories and the 32 hidden courses.
4. Verify reports, from Moodle itself: *32 of 32 present and correct, 4 rejected rows confirmed absent, 0 unexpected.*
5. Re-running the same file creates nothing and reports 32 as "already exists".
6. Everything works with LM Studio's model and this server. No cloud service is called.

## 3. Architecture

Python package `watt_moodle_mcp`, built on the official MCP Python SDK, stdio transport, and packaged with uv so it can be installed with `uvx`.

| Module | Responsibility | Moodle access |
|---|---|---|
| `config` | Loads the Moodle URL, token, work folder and optional department names. Requires `https://` unless `allow_insecure_http = true`. | none |
| `moodle_client` | REST client for `/webservice/rest/server.php`. **Hard-coded allowlist.** Any function not listed raises an error before any network call. Redacts the token from every error and log line. | yes |
| `workdir` | Creates and manages `inbox/ plans/ processed/ failed/ logs/`. Resolves file names only inside the work folder and rejects path traversal and absolute paths. | none |
| `sis_csv` | Parses and validates the CSV. Pure functions, no I/O beyond reading the given file. | none |
| `planner` | Combines validated rows with Moodle existence checks into a saved Plan. | read |
| `executor` | Carries out a Plan (categories, then courses). Dry-run by default. Writes the audit log. | write |
| `verifier` | Independently re-reads Moodle, then writes the reports and moves the source file. | read |
| `server` | Registers the 6 MCP tools and turns results and errors into plain-language text. | via the modules above |

Episode 1 allowlist:
- `core_webservice_get_site_info`
- `core_course_get_categories`
- `core_course_create_categories`
- `core_course_get_courses_by_field`
- `core_course_create_courses`

### Work folder

Set in config. Glenn's is `C:\Users\glenn\moodle-series\work\`:
```
inbox\       drop CSVs here
plans\       <plan_id>.json
processed\   <file>.csv + <plan_id>-report.md + <plan_id>-report.csv  (verify passed)
failed\      same files when verify finds a problem
logs\        audit.jsonl (one JSON line per Moodle write or attempted write)
```

### Configuration

The config lives in `config.toml` in the work folder. The `MOODLE_URL` and `MOODLE_TOKEN` environment variables override the file. The token never goes into the repo.

```toml
moodle_url = "https://moodle.example.edu"
moodle_token = "..."
allow_insecure_http = false
batch_size = 10

[departments]          # optional; default category name = the department code
BIOL = "Biology"
CHEM = "Chemistry"
```

## 4. MCP tools (6)

| Tool | Inputs | Does |
|---|---|---|
| `get_site_info` | none | Site name, Moodle version, the web-service user. A connection check. |
| `find_course` | `query` (shortname, ID number or CRN) | Looks the course up by ID number, then by shortname. Read only. |
| `list_inbox` | none | File name, size and modified time for each file in `inbox/`. |
| `plan_term_shells` | `file` (name in inbox) | Validate, check Moodle, save the plan, return a summary and `plan_id`. |
| `create_term_shells` | `plan_id`, `dry_run` (default `true`) | Carry out the saved plan, or show what it would do. |
| `verify_term_shells` | `plan_id` | Independent check of Moodle, then write the reports and move the source CSV. |

Tool descriptions are short and imperative, written for a 9B model. Each result begins with a one-line verdict and ends with a "Next step:" line naming the tool to call next.

## 5. Data flow and rules

### CSV input

Header: `term_code,crn,subject,course_number,section,course_code,title,instructor_username,instructor_email,start_date,end_date,department`

The file is read as UTF-8 and a leading BOM is accepted. A file that isn't valid UTF-8 or is missing a header column is rejected as a whole, before any row is checked.

### Row validation (a row is rejected for the first rule it fails)

1. A required field is empty: `term_code, crn, subject, course_number, section, course_code, title, instructor_username, start_date, end_date, department`. (`instructor_email` is optional.)
2. The term code differs from the first data row's term code. All rows in a file must be the same term.
3. A date is not `YYYY-MM-DD`.
4. The end date is before the start date.
5. The CRN repeats an earlier row. **The first occurrence wins**, and later ones are rejected and name the row they duplicate.
6. The full name is over 254 characters, or the shortname is over 100.

### Mapping to Moodle

- shortname = ID number = `<crn>.<term_code>` (for example `10101.202710`)
- full name = `<course_code> - <title>` (for example `BIOL-1010-A01 - Introductory Biology`)
- start and end dates are the CSV dates at 00:00 in the server's time zone, as Unix timestamps
- `visible = 0`, `format = topics`
- category = department category under the term category
- the instructor is validated and kept in the plan, but **not enrolled** in Episode 1

### Categories (term first)

- Term category: name from the term code (`202710` gives "Winter 2027"; `10` is Winter, `50` is Summer, `90` is Fall, and anything else falls back to the raw code), ID number `<term_code>`, top level.
- Department category: name from `[departments]` in config, otherwise the department code. ID number `<term_code>.<department>`, parent is the term category.
- The planner lists categories that already exist (matched by ID number) and ones it needs to create. The executor creates the missing ones before any course.

### Plan file (`plans/<plan_id>.json`)

`plan_id` is a UTC timestamp plus a short random suffix. The file holds:
- the source file name and SHA-256
- Moodle URL and site name
- the term
- the categories (existing or to create)
- the rows grouped as ready, rejected (with reason) or already existing (with Moodle course ID)
- the exact payload for each course
- a status (`planned`, `executing`, `executed`) and the per-row outcome

### Create

- Refuses if the source file's SHA-256 no longer matches the plan or the status is `executed`.
- Dry-run returns the categories and courses it would create, changes nothing and writes nothing to the audit log.
- The real run:
  1. Creates the missing categories.
  2. For each batch of up to `batch_size` courses, checks each course's ID number again, skips any that now exist, then calls `core_course_create_courses`.
  3. If a batch fails, retries that batch one course at a time and records each failure with Moodle's message.
- After each batch the plan file is updated with per-row outcomes, so a crashed run can be resumed by calling create again.
- Every write attempt appends to `logs/audit.jsonl` with the time, plan ID, function, ID numbers, result and Moodle IDs. The token is never logged.

### Verify

For each ready row, verify checks in Moodle that:
- the course exists by ID number
- the shortname matches
- it is hidden
- the category ID is its department category
- the start and end dates match

For each rejected row it checks that no course exists with its ID number. Existing categories and courses that weren't part of this plan are ignored, not counted as unexpected.

Verify writes `<plan_id>-report.md` (summary plus a table) and `<plan_id>-report.csv` (one line per row: outcome and reason). It moves the CSV and reports to `processed/` if everything passed, otherwise to `failed/`.

## 6. Errors

- Results are plain language, never stack traces.
- Moodle error codes are mapped to an action, for example `invalidtoken` becomes "The token was rejected; check `moodle_token` in config.toml", and an access exception lists the missing permission or function.
- A function missing from the allowlist is a programming error with a clear message. It is never forwarded to Moodle.
- On network errors and timeouts, the server retries read calls up to 2 times. Write calls are not retried automatically. The per-row re-check before creating makes a manual re-run safe.

## 7. Testing

TDD with pytest.
- `sis_csv`: the real `sis_export_202710.csv` is a test fixture. Expected result: 32 valid, and rejections at CRNs 10110 (second occurrence), 10990, 10991 and 10992, each for the documented reason. ENGL-3030-A01's title round-trips with the accented characters intact.
- `planner`, `executor`, `verifier`: tested against a `FakeMoodle` that records calls and keeps courses and categories in memory. Cases covered:
  - a clean run
  - a re-run (everything already exists)
  - a batch failure falling back to single creates
  - a crash after the first batch, then a resume
  - the source file changed after planning
  - a course deleted between create and verify (verify fails and the files go to `failed/`)
- `moodle_client`: the allowlist refusal, token redaction, and the error mapping.
- `workdir`: path traversal is refused.
- End-to-end: one manual run against the VPS Moodle once it's installed. This is the go/no-go before recording.

## 8. Moodle setup

- **On camera (A):** by hand in the admin UI.
  1. Enable web services and the REST protocol.
  2. Create the user `watt-mcp-bot`.
  3. Create the role `Watt MCP` at system context with `webservice/rest:use`, `moodle/course:create`, `moodle/course:view`, `moodle/course:viewhiddencourses`, `moodle/category:manage` and `moodle/category:viewhiddencategories`.
  4. Create the external service "Watt MCP" (authorised users only) with exactly the 5 allowlisted functions.
  5. Create the token.
- **Shipped (B):** `scripts/moodle_setup.php`, a CLI script run as the web-server user, does the same steps idempotently and prints the token.
- The required capability list is checked during the end-to-end run, and the script and docs are corrected if Moodle needs something more.

## 9. Packaging and release

- `pyproject.toml` with the entry point `watt-moodle-mcp`. A `watt-moodle-mcp init` subcommand creates the work folder and a commented `config.toml`.
- The README covers install with uvx, the LM Studio `mcp.json` snippet, the Moodle setup (link to A, and B), and credits sernobre-moodle-mcp for the check-before-create idea.
- Tag `v0.1.0-ep1`. Each episode adds a tag and a changelog entry listing the new allowlisted functions and permissions.

## 10. Open items

- Create the GitHub org `wattengineworks`.
- Confirm Moodle's version on the VPS, then confirm the function names and capabilities against that version.
- The model choice (9B or 35B) is decided in the spike, using the finished server.

## 11. Amendments found while planning (2026-11-28)

1. The MCP Python SDK is 2.x. The server class is `MCPServer` (`mcp.server.mcpserver`); `FastMCP` no longer exists.
2. Course dates use a `timezone` config key (default `UTC`; Glenn: `America/Winnipeg`) instead of "the server's time zone", which the Moodle API does not expose.
3. The role also needs `moodle/course:visibility` (to create hidden courses), so the role has 7 capabilities.
4. Verify does not absence-check a duplicate-CRN row, because its ID number belongs to the kept first occurrence. For the fixture it reports 3 rejected rows confirmed absent and 1 "not separately checked".
