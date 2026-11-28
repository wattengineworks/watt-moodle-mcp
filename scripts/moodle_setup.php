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
