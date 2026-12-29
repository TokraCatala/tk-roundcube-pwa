#!/bin/bash
# A throw-away webmail to test the plugin: Roundcube (SQLite) + Dovecot + a pretend SMTP server,
# all on the test machine. Only for a test machine or container, never on a real server:
# it has a fixed password and it rewrites the configuration of the Roundcube you give it.
#
#   lab.sh FOLDER_WITH_A_COMPLETE_ROUNDCUBE
#
# As root. Needs dovecot-imapd (2.3), php-cli, php-sqlite3, sqlite3 and python3. The device
# password tests also need the plugin twofactor_gauthenticator inside that Roundcube.
set -eu
[ "$(id -u)" = 0 ] || { echo "Run it as root, in a test machine." >&2; exit 1; }
HERE=$(dirname "$(readlink -f "$0")")
RC=$(readlink -f "$1"); L=/tmp/pwa-lab
[ -f "$RC/SQL/sqlite.initial.sql" ] || { echo "There is no Roundcube in $RC" >&2; exit 1; }
rm -rf "$L"; mkdir -p "$L/mail" "$L/run" /tmp/shots
id vmail >/dev/null 2>&1 || useradd --system --user-group --no-create-home vmail
id rcweb >/dev/null 2>&1 || useradd --system --user-group --no-create-home rcweb

# Two kinds of password, as on the real server: the mailbox one only from 127.0.0.1,
# the device ones (name_app-something) from 127.0.0.2
cat >"$L/dovecot.conf" <<CONF
protocols = imap
listen = 127.0.0.1, 127.0.0.2
base_dir = $L/run
log_path = $L/dovecot.log
ssl = no
disable_plaintext_auth = yes
mail_location = maildir:$L/mail/%u
passdb {
  driver = passwd-file
  args = $L/aparells
  username_filter = *_*@*
  result_failure = return-fail
  result_internalfail = return-fail
}
passdb {
  driver = static
  args = password=prova allow_nets=127.0.0.1
}
userdb {
  driver = static
  args = uid=vmail gid=vmail home=$L/mail/%u
}
namespace inbox {
  inbox = yes
}
# no delay that grows with each failed sign-in: the tests compare times
service anvil {
  unix_listener anvil-auth-penalty {
    mode = 0
  }
}
service imap-login {
  inet_listener imap {
    port = 10143
  }
}
CONF
: >"$L/aparells"
M="$L/mail/anna@example.test"; mkdir -p "$M/new" "$M/cur" "$M/tmp"
for i in 1 2 3; do printf 'From: Pere <pere@example.test>\nTo: anna@example.test\nSubject: Correu de prova %s\nDate: Tue, 29 Dec 2026 1%s:00:00 +0100\nMessage-ID: <%s@example.test>\n\nHola, aquest es el correu de prova %s.\n' $i $i $i $i >"$M/new/$i.lab"; done
chown -R vmail:vmail "$L/mail"
dovecot -c "$L/dovecot.conf"

sqlite3 "$L/db.sqlite" <"$RC/SQL/sqlite.initial.sql"
PLUGINS="'archive', 'zipdownload'"
[ ! -d "$RC/plugins/twofactor_gauthenticator" ] || PLUGINS="$PLUGINS, 'twofactor_gauthenticator'"
cat >"$RC/config/config.inc.php" <<CONF
<?php
\$config['db_dsnw'] = 'sqlite:///$L/db.sqlite?mode=0640';
\$config['imap_host'] = '127.0.0.1:10143';
\$config['smtp_host'] = 'localhost:10025';
\$config['smtp_user'] = '%u';
\$config['smtp_pass'] = '%p';
\$config['des_key'] = 'only-for-the-test-lab-24';
\$config['product_name'] = 'Correu de prova';
\$config['language'] = 'ca_ES';
\$config['log_logins'] = true;
\$config['plugins'] = [$PLUGINS];
CONF
chown rcweb:rcweb "$L/db.sqlite" "$L"
chown -R rcweb:rcweb "$RC"

"$HERE/../install.sh" --path "$RC" --web rcweb
echo "\$config['pwa_app_device_login'] = true;" >>"$RC/plugins/pwa_app/config.inc.php"

nohup python3 -I "$HERE/fakesmtp.py" </dev/null >"$L/smtp.out" 2>&1 &
# no router script, or static.php does not work. No opcache: the tests change the
# configuration and expect the very next request to see it
cd "$RC"
nohup runuser -u rcweb -- env PHP_CLI_SERVER_WORKERS=4 php -d opcache.enable=0 -S localhost:8088 -t public_html </dev/null >"$L/php.log" 2>&1 &
chmod 711 "$L"
sleep 2
echo "Lab ready at http://localhost:8088  (anna@example.test / prova)"
echo "  python3 $HERE/test_pwa.py http://localhost:8088 /tmp/shots"
echo "  python3 $HERE/test_device.py"
echo "  python3 $HERE/test_accounts.py"
echo "  python3 $HERE/test_reopen.py"
echo "  to stop it:  pkill -f 'fakesmtp.py|localhost:8088'; pkill -f $L/dovecot.conf"
