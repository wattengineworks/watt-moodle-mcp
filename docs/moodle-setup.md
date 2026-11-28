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
