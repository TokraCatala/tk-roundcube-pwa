# Staying signed in to the app: setting up the server

[Català](device-login.ca.md)

The plugin alone already gives you the app: you sign in with your usual password and phone code. This is
for the next step: an app that **stays signed in** and can hold **several mailboxes**. For that, each
phone signs in with a password of its own, the one of an «app» device.

For Dovecot 2.4 and Postfix (Ubuntu 26.04, with or without Virtualmin). It also works if you already have
device passwords made some other way: those of the app go in a file of their own and **do not touch the
ones you have**.

> **Before you start.** Whoever has the password of an «app» device opens the webmail from anywhere,
> without the phone code. Back up the server, or try it on a test one first.

Run everything as `root`. Put your own mailbox instead of `anna@example.com`.

## 1. See what you have (changes nothing)

```sh
dovecot --version; postconf -h mail_version; php -v | head -1
echo "--- how people sign in to Dovecot"; doveconf -n | sed -n '/^passdb/,/^}/p'
echo "--- cache: $(doveconf -h auth_cache_size)"
postconf smtpd_sasl_type
for p in 143 587; do timeout 5 bash -c "</dev/tcp/127.0.0.2/$p" 2>/dev/null && echo "127.0.0.2:$p answers" || echo "127.0.0.2:$p does NOT answer"; done
doveadm user anna@example.com
```

| What you see | What it means |
|---|---|
| Dovecot 2.3 | This guide is not for you: the configuration is written in another way. |
| `smtpd_sasl_type = dovecot` | Good. |
| `smtpd_sasl_type = cyrus` | The app will read mail but **not send it**. Stop here and solve that first. |
| `127.0.0.2:143 does NOT answer` | Dovecot only listens on some addresses: see `listen`. For 587, see `inet_interfaces` in Postfix. If your Roundcube uses 993 and 465, try those ports. |
| The cache is not `0` | After removing a device, run `doveadm auth cache flush`. |
| `doveadm user` does not find the mailbox | Your Dovecot calls it something else. Find that name: step 4 needs it. |

## 2. Install the plugin

```sh
cd /root && git clone https://github.com/TokraCatala/tk-roundcube-pwa
cd tk-roundcube-pwa && ./install.sh
```

If it does not find Roundcube, tell it where it is: `./install.sh --path /home/…/public_html`. If
something fails, everything goes back to how it was.

Now check that the webmail still works with your usual password.

## 3. Tell Dovecot about «app» devices

```sh
install -m 640 -o root -g dovecot /dev/null /etc/dovecot/pwa-app
cat >/etc/dovecot/conf.d/01-pwa-app.conf <<'END'
# Devices of the webmail app (tk-roundcube-pwa): mailbox_app@domain and mailbox_app-name@domain
passdb pwa-app {
  driver = passwd-file
  passwd_file_path = /etc/dovecot/pwa-app
  username_filter = *_app@* *_app-*@*
  result_failure = return-fail
  result_internalfail = return-fail
}
END
doveconf -n >/dev/null && systemctl reload dovecot
doveconf -n | grep '^passdb'
```

**`passdb pwa-app` must be the first one** in the list. If it is not, there is another one earlier in
`dovecot.conf`: move this block above it.

If `doveconf` shows an error, delete `/etc/dovecot/conf.d/01-pwa-app.conf` and reload Dovecot.

## 4. Make the password of a phone

```sh
B=anna@example.com                 # the mailbox, as it signs in to the webmail
N=${B%@*}_app@${B#*@}              # the name of the device: anna_app@example.com
C=$(openssl rand -hex 10 | sed 's/..../&-/g; s/-$//')
H=$(openssl passwd -6 -stdin <<<"$C")
if grep -q "^$N:" /etc/dovecot/pwa-app; then echo "There is already a $N: remove it first"; else
  echo "$N:{SHA512-CRYPT}$H::::::user=$B allow_nets=127.0.0.2/32" >>/etc/dovecot/pwa-app
  echo "User: $N"; echo "Password: $C"
fi
```

- One device for each phone. For the second one, put `_app-tablet@` instead of `_app@`.
- `user=` is the name Dovecot gives to the mailbox (the one of `doveadm user` in step 1).
- `allow_nets=127.0.0.2/32` makes this password good **only** for the app: not for a mail program, nor
  anywhere else.
- The name of the mailbox cannot have a `_`.

**Check it** before going on (each command asks for the password):

```sh
doveadm auth test -x rip=127.0.0.2 "$N"      # must say: auth succeeded
doveadm auth test -x rip=127.0.0.1 "$N"      # must say: auth failed
doveadm auth test -x rip=203.0.113.10 "$N"   # must say: auth failed
```

If the second or the third says `auth succeeded`, stop: some other rule accepts that name.

## 5. Turn it on

```sh
F=/home/…/public_html/plugins/pwa_app/config.inc.php     # inside the folder of your Roundcube
sed -i "s/^\(\$config\['pwa_app_device_login'\] = \)false;/\1true;/" "$F"
grep device_login "$F"                                   # must end in: true;
systemctl reload 'php*-fpm'
```

If you have Fail2Ban, it must never ban the server itself: in `[DEFAULT]` of `/etc/fail2ban/jail.local`,
add `127.0.0.0/8 ::1` to `ignoreip`, then `systemctl reload fail2ban`. Otherwise one phone with an old
password could leave everybody without the app.

## 6. On the phone

1. If the mailbox has never used the webmail, sign in to it once from a computer.
2. Open the webmail on the phone and install it: «Install app» (Android) or Share → «Add to Home
   Screen» (iPhone).
3. **Open it from its icon** and sign in with the user and password of the device (step 4), not with your
   usual ones.
4. Close it completely and open it again: you must still be in.

To add another mailbox, make a device for it (step 4). In the app, tap your address, above the folders,
and choose «Add an account…».

## If you lose a phone

```sh
sed -i '/^anna_app@example\.com:/d' /etc/dovecot/pwa-app
doveadm auth cache flush; doveadm kick anna@example.com
```

If the app had several mailboxes, remove the device of each one.

## If it does not work

| What happens | What to look at |
|---|---|
| You were in and, when you open it again, it asks for the password | You signed in with your usual password and not the device's, or from the browser and not from the icon. It needs version 0.3.1 or later. |
| It does not accept the device | Dovecot's log, and the three checks of step 4. |
| You get in but cannot send | `smtpd_sasl_type` must be `dovecot`. If Postfix only lets each user send from their own address, the name it gets is the one in `user=`. |
| You use `identity_switch` | `pwa_app` must come before it in the list of plugins (`install.sh` does that). It does not run in the app: change mailbox from the address. |
| You use a second-factor plugin other than `twofactor_gauthenticator` | It may ask the app for the code too, or end the session. Not tested. |

## Removing it all

```sh
/root/tk-roundcube-pwa/install.sh --remove
rm -f /etc/dovecot/conf.d/01-pwa-app.conf /etc/dovecot/pwa-app
doveconf -n >/dev/null && systemctl reload dovecot
```
