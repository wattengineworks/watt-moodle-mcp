# Changelog

## v0.1.0-ep1 (Episode 1: new-term course shells)

- Tools: get_site_info, find_course, list_inbox, plan_term_shells, preview_term_shells (read only),
  create_term_shells (the only tool that writes; no dry_run flag), verify_term_shells.
- Moodle functions allowlisted: core_webservice_get_site_info, core_course_get_categories,
  core_course_create_categories, core_course_get_courses_by_field, core_course_create_courses.
- Moodle capabilities needed: webservice/rest:use, moodle/course:create, moodle/course:view,
  moodle/course:viewhiddencourses, moodle/course:visibility, moodle/category:manage,
  moodle/category:viewhiddencategories.
