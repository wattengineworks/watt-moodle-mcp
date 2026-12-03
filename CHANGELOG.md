# Changelog

## v0.1.2-ep1 (Episode 1: large SIS files) - use this

- Large files: the preview no longer lists every course. Over 40 courses, the model gets counts per department, the first 10 courses and the path to `plans/<plan-id>-preview.csv`. A 2,000-row preview was about 53,000 tokens (more than a 32k context); it is now about 800 at any size.
- New: `plans/<plan-id>-rejected.csv`, written at plan time, lists every rejected row (line, CRN, course code, reason). The chat lists at most 20, then "...and N more".
- Faster: plan and verify look courses up 6 at a time (500 rows: 47 s to 15 s on our test VPS).
- README: add `"timeout": 600000` to the LM Studio entry; LM Studio timed out planning 5,000 rows without it.
- Dev: `scripts/make_big_term.py` makes fake files of any size; 63 tests.

## v0.1.1-ep1 (Episode 1: new-term course shells)

- Split `preview_term_shells` (read only) from `create_term_shells` (writes, no `dry_run` flag), so an Ask prompt in your client always means a write.
- README: install steps (uvx from the release zip, no Git needed), LM Studio mcp.json, undo.

- Fixed: `verify_term_shells` on a plan with nothing to create no longer tells the model to call `create_term_shells`. If everything already exists it verifies normally; if no row is usable it says nothing more to do.

- Tools: get_site_info, find_course, list_inbox, plan_term_shells, preview_term_shells (read only),
  create_term_shells (the only tool that writes; no dry_run flag), verify_term_shells.
- Moodle functions allowlisted: core_webservice_get_site_info, core_course_get_categories,
  core_course_create_categories, core_course_get_courses_by_field, core_course_create_courses.
- Moodle capabilities needed: webservice/rest:use, moodle/course:create, moodle/course:view,
  moodle/course:viewhiddencourses, moodle/course:visibility, moodle/category:manage,
  moodle/category:viewhiddencategories.

## v0.1.0-ep1 - superseded, do not use

- First tag. Six tools; `create_term_shells` previews and writes from one tool (`dry_run` flag), so a client Ask prompt also fires on harmless previews. Missing the verify fix above.
