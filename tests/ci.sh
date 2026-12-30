#!/bin/bash
# Runs every test, each one in a fresh lab (see lab.sh). This is what GitHub runs on each push.
# Only for a test machine or container, never on a real server.
#
#   ci.sh FOLDER_WITH_A_COMPLETE_ROUNDCUBE     (with the plugin twofactor_gauthenticator inside)
#
# As root. That folder is only read: each test gets a copy of it in /tmp/lab/web.
set -u
HERE=$(dirname "$(readlink -f "$0")")
SOURCE=$(readlink -f "$1")
[ -d "$SOURCE/plugins/twofactor_gauthenticator" ] || { echo "No plugin twofactor_gauthenticator in $SOURCE" >&2; exit 1; }
RC=/tmp/lab/web
[ "$SOURCE" != "$RC" ] || { echo "Give a folder other than $RC" >&2; exit 1; }

stop() {
  pkill -f '[f]akesmtp\.py'; pkill -f '[l]ocalhost:8088'; pkill -f '[p]wa-lab/dovecot\.conf'
  sleep 2
}

failed=
for t in pwa device review accounts reopen; do
  echo; echo "===== test_$t ====="
  stop
  rm -rf "$RC"; mkdir -p "$(dirname "$RC")"; cp -a "$SOURCE" "$RC"
  bash "$HERE/lab.sh" "$RC" >/tmp/lab.out 2>&1 || { cat /tmp/lab.out; exit 1; }
  case $t in
    pwa) python3 "$HERE/test_pwa.py" http://localhost:8088 /tmp/shots ;;
    review) python3 "$HERE/test_review.py" "$RC" ;;
    accounts) python3 "$HERE/test_accounts.py" http://localhost:8088 "$RC" ;;
    *) python3 "$HERE/test_$t.py" ;;
  esac || failed="$failed test_$t"
done
stop
echo
[ -z "$failed" ] || { echo "FAILED:$failed"; exit 1; }
echo "All tests passed"
