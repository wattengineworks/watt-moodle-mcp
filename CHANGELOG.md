# Changelog

## v0.1.1-ep1 (Episode 1: new-term course shells) - use this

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
