#!/bin/bash
# tk-roundcube-pwa — installs, updates and removes the plugin pwa_app
#
#   sudo ./install.sh              installs or updates
#   sudo ./install.sh --remove     removes it
#   sudo ./install.sh --status     is it installed, and does it work
#
#   --path DIR    where Roundcube is, if it is not found by itself
#   --web USER    the user that runs PHP for the webmail, if the guess is wrong
#   --url URL     the address of the webmail: also checks it from outside
#
# Nothing is left half done: if the plugin does not work, everything goes back to how it was.
# License: GPL-3.0-or-later
set -u
export LC_ALL=C.UTF-8 PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
umask 022
HERE=$(dirname "$(readlink -f "$0")")
P=pwa_app DO=install RC="" WEB="" URL="" ROOT=""
[ "$(id -u)" = 0 ] && ROOT=1
say() { printf '%s\n' "$*"; }
good() { printf '  \033[32mOK\033[0m    %s\n' "$*"; }
bad() { printf '  \033[31mFAIL\033[0m  %s\n' "$*"; }
die() { printf '%s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do case $1 in
  --remove) DO=remove ;;
  --status) DO=status ;;
  --path) RC=${2:-}; shift ;;
  --web) WEB=${2:-}; shift ;;
  --url) URL=${2:-}; shift ;;
  --help | -h) sed -n '2,13s/^# \{0,1\}//p' "$0"; exit 0 ;;
  *) die "I do not know «$1». See: $0 --help" ;;
esac; shift; done

is_rc() { [ -f "$1/program/include/iniset.php" ] && [ -f "$1/config/config.inc.php" ] && [ -d "$1/plugins" ]; }
if [ -n "$RC" ]; then RC=$(readlink -f "$RC"); is_rc "$RC" || die "There is no working Roundcube in $RC"
else
  L=() S=" "
  for d in /var/lib/roundcube /usr/share/roundcube /usr/share/roundcubemail /usr/share/webapps/roundcubemail /var/www/* /var/www/html/* /var/www/*/* /srv/www/* /srv/http/* /opt/* /home/*/public_html /home/*/public_html/* /home/*/domains/*/public_html /home/*/domains/*/public_html/*; do
    is_rc "$d" || continue; c=$(readlink -f "$d/config/config.inc.php"); case "$S" in *" $c "*) continue ;; esac; S="$S$c "; L+=("$d")
  done
  case ${#L[@]} in
    0) die "Roundcube was not found. Say where it is: $0 --path /var/www/roundcube" ;;
    1) RC=${L[0]} ;;
    *) die "There is more than one Roundcube. Say which one with --path: ${L[*]}" ;;
  esac
fi
command -v php >/dev/null || die "The php command is missing (package php-cli)"
VER=$(sed -n "s/.*RCMAIL_VERSION'*, *'\([^']*\)'.*/\1/p" "$RC/program/include/iniset.php" | head -1)
case $VER in 1.[67].* | 1.[89].* | [2-9].*) ;; *) die "Roundcube 1.6 or later is needed, and this one is ${VER:-unknown}" ;; esac
CC=$(readlink -f "$RC/config/config.inc.php")
own() { stat -Lc %U "$1" 2>/dev/null; }
[ -n "$WEB" ] || for d in temp logs; do WEB=$(own "$RC/$d"); [ -n "$WEB" ] && [ "$WEB" != root ] && [ "$WEB" != UNKNOWN ] && break; done
if [ -n "$ROOT" ]; then getent passwd "$WEB" >/dev/null && [ "$WEB" != root ] || die "I cannot tell which user runs the webmail. Say it with --web"; else WEB=$(id -un); fi
# Each file is written by the owner of its folder: root never writes where another user could have left a link
as() { local u=$1; shift; if [ -n "$ROOT" ] && [ "$u" != root ]; then runuser -u "$u" -- "$@"; else "$@"; fi; }
PO=$(own "$RC/plugins"); CO=$(own "$(dirname "$CC")")
T=$(mktemp -d) || exit 1; trap 'rm -rf "${T:?}"' EXIT; chmod 755 "$T"
mkdir -m 700 "$T/own" || exit 1      # the configuration has passwords: its copies go here
PHPWEB() { as "$WEB" env HOME=/tmp php -d display_errors=stderr -d error_reporting=5 "$@"; }

A='// >>> tk-roundcube-pwa'; Z='// <<< tk-roundcube-pwa'
as "$CO" test -r "$CC" || die "I cannot read $CC"
# without its closing line, taking the block out would take everything after it
if as "$CO" grep -q "^$A" "$CC" && ! as "$CO" grep -q "^$Z" "$CC"; then
  die "In $CC the line «$A» has lost its closing line «$Z». Put it back after the line that follows, or take both out, and try again. Nothing was changed."
fi
is_on() { as "$CO" grep -qxF "$A" "$CC" && [ -f "$RC/plugins/$P/$P.php" ]; }
set_enabled() { # 1 or 0: one marked block at the end of the configuration
  as "$CO" cat "$CC" >"$T/own/old" || return 1
  sed -e "\|^$A|,\|^$Z|d" "$T/own/old" | php -r '$t = rtrim(stream_get_contents(STDIN)); if (substr($t, -2) === "?>") { $t = rtrim(substr($t, 0, -2)); } echo $t, "\n";' >"$T/own/new"
  # first in the list, except for the plugins that guard the second factor and must stay ahead
  local list="(array) (\$config['plugins'] ?? [])"
  [ "$1" = 0 ] || printf '%s\n%s\n%s\n' "$A" "\$config['plugins'] = array_values(array_unique(array_merge(array_values(array_intersect($list, ['tokra_codi', 'twofactor_gauthenticator'])), ['$P'], $list)));" "$Z" >>"$T/own/new"
  php -l "$T/own/new" >/dev/null 2>&1 || return 1
  cmp -s "$T/own/old" "$T/own/new" && return 0
  as "$CO" sh -c 'cat >"$1"' _ "$CC" <"$T/own/new" 2>/dev/null && as "$CO" cat "$CC" | cmp -s - "$T/own/new" && return 0
  as "$CO" sh -c 'cat >"$1"' _ "$CC" <"$T/own/old"; return 1
}
cat >"$T/check.php" <<'PHP'
<?php
// Starts Roundcube from the command line, as the web user, and loads the plugin with it
$_SERVER['REMOTE_ADDR'] = '127.0.0.1'; define('INSTALL_PATH', rtrim($argv[1], '/') . '/'); chdir(INSTALL_PATH);
require INSTALL_PATH . 'program/include/iniset.php';
$rc = rcmail::get_instance(0, 'cli');
if (($argv[2] ?? '') !== '') {
    $p = $argv[2];
    if (!in_array($p, (array) $rc->config->get('plugins'))) { fwrite(STDERR, "$p is not in the list of plugins\n"); exit(1); }
    require_once INSTALL_PATH . "plugins/$p/$p.php"; $x = new $p($rc->plugins); $x->load_config('config.inc.php.dist'); $x->load_config();
}
echo "fine\n";
PHP
chmod 644 "$T/check.php"
works() { WHY=$(PHPWEB "$T/check.php" "$RC" "$@" 2>&1 >"$T/out" | grep -v '^$' | tail -1 | cut -c1-200); grep -qx fine "$T/out"; }
# Ends the open sessions of device passwords, if Roundcube keeps them in its database
cat >"$T/sessions.php" <<'PHP'
<?php
$_SERVER['REMOTE_ADDR'] = '127.0.0.1'; define('INSTALL_PATH', rtrim($argv[1], '/') . '/'); chdir(INSTALL_PATH);
require INSTALL_PATH . 'program/include/iniset.php';
$rc = rcmail::get_instance(0, 'cli');
if ($rc->config->get('session_storage', 'db') !== 'db') { echo "other\n"; exit; }
$db = $rc->get_dbh(); $table = $db->table_name('session', true); $ids = [];
$r = $db->query("SELECT sess_id, vars FROM $table");
while ($r && ($row = $db->fetch_assoc($r))) {
    if (strpos((string) base64_decode($row['vars']), 'pwa_app_device|') !== false) { $ids[] = $row['sess_id']; }
}
foreach ($ids as $id) { $db->query("DELETE FROM $table WHERE sess_id = ?", $id); }
if (!$r || $db->is_error()) { fwrite(STDERR, "the sessions cannot be read\n"); exit(1); }
echo "fine\n";
PHP
chmod 644 "$T/sessions.php"
end_sessions() {
  case $(PHPWEB "$T/sessions.php" "$RC" 2>/dev/null) in
    fine) return 0 ;;
    other) say "  Sessions are not in the database here: restart where they are kept, to end those of device passwords" ;;
    *) bad "I could not end the open sessions of device passwords" ;;
  esac
}
# device sign-in off, before the files go away
device_off() {
  [ -f "$D/config.inc.php" ] || return 0
  as "$PO" sh -c 'printf "\n\$config[\047pwa_app_device_login\047] = false;\n" >>"$1"' _ "$D/config.inc.php" || return 1
}
reload_php() {
  local u; [ -n "$ROOT" ] && command -v systemctl >/dev/null || return 0
  for u in $(systemctl list-units --plain --no-legend --state=active 'php*fpm*.service' 2>/dev/null | awk '{print $1}'); do systemctl reload "$u" 2>/dev/null; done; return 0
}
outside() { # the three files a phone asks for, through the real web server
  [ -n "$URL" ] || return 0; command -v curl >/dev/null || { bad "curl is missing: not checked from outside"; return 1; }
  local u=${URL%/}/ what type r=0 got
  for what in "manifest application/manifest+json" "sw text/javascript" "offline text/html" "icon&_file=icon-192.png image/png"; do
    type=${what#* }; what=${what% *}
    got=$(curl -s -m 20 -o /dev/null -w '%{http_code} %{content_type}' "$u?_task=login&_pwa=$what")
    case $got in "200 $type"*) good "from outside: ${what%%&*}" ;; *) bad "from outside: ${what%%&*} answers «$got»"; r=1 ;; esac
  done
  return $r
}

say "Roundcube $VER in $RC (PHP runs as $WEB)"
say "tk-roundcube-pwa is a TEST VERSION, not final: try it on a copy of your server first."
D=$RC/plugins/$P
[ ! -L "$D" ] || die "$D is a link: I do not touch it"
case $DO in
  install)
    works || die "This Roundcube does not start from the command line, so I cannot check anything. Nothing was changed. It says: $WHY"
    was=0; is_on && was=1
    N=$D.new
    as "$PO" sh -c 'rm -rf "$1" && mkdir "$1"' _ "$N" || die "I cannot write in $RC/plugins"
    back() { set_enabled $was; as "$PO" sh -c 'if [ -d "$1.old" ]; then rm -rf "$1" && mv "$1.old" "$1"; elif [ "$2" = 0 ]; then rm -rf "$1"; fi; rm -rf "$1.new"' _ "$D" "$had"; reload_php; }
    had=0; [ ! -d "$D" ] || had=1
    tar -C "$HERE/plugins/$P" --owner=0 --group=0 -cf - . | as "$PO" sh -c 'umask 022; tar -C "$1" --no-same-owner --no-same-permissions -xf -' _ "$N" || { back; die "I cannot copy the files. Everything is as before"; }
    if [ -f "$D/config.inc.php" ]; then as "$PO" cp -p "$D/config.inc.php" "$N/config.inc.php"; else as "$PO" cp "$N/config.inc.php.dist" "$N/config.inc.php"; fi
    # the key for "stay signed in" with a device password, one of its own for this server
    as "$PO" php -r '$f = $argv[1]; $t = file_get_contents($f); if (!preg_match("/pwa_app_key.\]\s*=/", $t)) { $t .= "\n\$config[\x27pwa_app_key\x27] = \x27\x27;\n"; }
        $t = preg_replace("/(pwa_app_key\x27\]\s*=\s*)\x27\x27/", "\${1}\x27" . base64_encode(random_bytes(32)) . "\x27", $t);
        // the earlier default also let in names like "apple": only the default is changed
        $t = str_replace("\x27/^([^@_]+)_app[a-z0-9.-]*(@[^@]+)?$/\x27", "\x27/^([^@_]+)_app(?:-[a-z0-9.-]*)?(@[^@]+)?$/\x27", $t);
        file_put_contents($f, $t);' "$N/config.inc.php" || { back; die "I cannot write the key. Everything is as before"; }
    # the key is in it: nobody else on the machine needs to read it
    if [ "$PO" = "$WEB" ]; then as "$PO" chmod 600 "$N/config.inc.php"
    elif [ -n "$ROOT" ] && [ "$PO" = root ]; then chgrp "$(id -gn "$WEB")" "$N/config.inc.php" && chmod 640 "$N/config.inc.php"
    fi
    # themes of your own are kept through an update
    as "$PO" sh -c 'for t in "$1"/themes/*; do [ -d "$t" ] && [ ! -L "$t" ] || continue; [ -e "$1.new/themes/${t##*/}" ] || cp -R -P -p "$t" "$1.new/themes/" || exit 1; done' _ "$D" || { back; die "I cannot keep your themes. Everything is as before"; }
    as "$PO" sh -c 'rm -rf "$1.old"; [ ! -d "$1" ] || mv "$1" "$1.old"; mv "$1.new" "$1"' _ "$D" || { back; die "I cannot put the new files. Everything is as before"; }
    if set_enabled 1 && works $P; then as "$PO" rm -rf "$D.old"; reload_php; good "$P is installed"
    else back; die "It does not work here: ${WHY:-the configuration of Roundcube}. Everything is as before"; fi
    outside || exit 1
    say "On the phone, open the webmail (https) and choose «Install app» (Android) or Share → «Add to Home Screen» (iPhone)." ;;
  remove)
    # in this order, so that no device session is ever left without the plugin
    device_off || die "I cannot write in $D"
    end_sessions
    set_enabled 0 || die "I cannot change $CC"
    for t in "$D"/themes/*; do
      [ -d "$t" ] && [ ! -L "$t" ] && [ ! -d "$HERE/plugins/$P/themes/${t##*/}" ] || continue
      mkdir -p "$HERE/themes-saved" && cp -R -P "$t" "$HERE/themes-saved/" && say "  Your theme «${t##*/}» is saved in $HERE/themes-saved"
    done
    as "$PO" rm -rf "$D"; reload_php; end_sessions; good "$P is removed. Delete the icon from the phones by hand" ;;
  status)
    if is_on; then if works $P; then good "$P"; else bad "$WHY"; exit 1; fi; outside || exit 1; else say "  $P is not installed"; fi ;;
esac
