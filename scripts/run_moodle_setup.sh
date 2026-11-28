#!/bin/bash
# Runs scripts/moodle_setup.php as www-data. Run with: sudo bash /home/glenn/run_moodle_setup.sh
# Output (incl. the web-service token on success) goes ONLY to /home/glenn/.moodle-ws-output (mode 600).
install -m 644 /home/glenn/moodle_setup.php /tmp/moodle_setup.php
umask 077
if sudo -u www-data php /tmp/moodle_setup.php --moodle-root=/var/www/moodle > /home/glenn/.moodle-ws-output 2>&1; then
  echo RUN_OK
else
  echo RUN_FAILED
  echo "--- error output ---"
  cat /home/glenn/.moodle-ws-output
fi
rm -f /tmp/moodle_setup.php
chown glenn:glenn /home/glenn/.moodle-ws-output
wc -l /home/glenn/.moodle-ws-output
