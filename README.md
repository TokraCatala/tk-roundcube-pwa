# tk-roundcube-pwa — your Roundcube as an app, without any app store

[Català](README.ca.md)

> **⚠️ Test version, not final.** Tried in a lab, on a copy of a server with Ubuntu 26.04 and on one live
> server; still very little on real phones. Try it on a copy of your server first. Design and options may
> still change.

A Roundcube plugin that lets you install your own webmail on Android, iPhone and computers as an app
(a PWA): its own icon, full screen, and no Play Store, App Store or particular browser. The mail stays
on your server; the phone keeps none of it.

![Scheduling a message on a phone](docs/send-later-phone.png)

## What it does

- **Installable**: icon, name, full screen, shortcuts to "Compose" and "Contacts".
- **Back button** behaves as in an app: it closes what is open (a menu, a message, the folders)
  one step at a time instead of leaving the webmail.
- **No connection**: shows a small page of its own. No message is ever stored on the device.
- **Scheduled sending on phones**: if you use the plugin `si_send_later`, its button, hidden by the
  Elastic skin on small screens, appears in the bottom bar (the picture above). The sending itself is
  done by that plugin.
- **Optional, off by default**: "Share to" from other apps, `mailto:` links, and signing in with a
  **device password**, like a mail program.

It does not send push notifications.

## Requirements

Roundcube 1.6 or later, PHP 7.4 or later, **HTTPS**. Tried with Roundcube 1.7.7, PHP 8.3 and Chromium
pretending to be a phone, with the Elastic and `si_outlook_fluent` skins; and with PHP 8.5 and Ubuntu 26.04.

## Install

```sh
git clone https://github.com/TokraCatala/tk-roundcube-pwa
cd tk-roundcube-pwa
sudo ./install.sh --url https://webmail.example.com   # finds Roundcube by itself; --path if not
sudo ./install.sh --status
sudo ./install.sh --remove
```

The installer puts `pwa_app` **first** in the list of plugins, creates a key of its own for your
server, checks that Roundcube still starts and, if it does not, puts everything back.

`--url` is only for the check from outside. On a copy of a server whose name still points to the live
one, leave it out.

On the phone open the webmail and choose «Install app» (Android) or Share → «Add to Home Screen»
(iPhone).

## Settings

`plugins/pwa_app/config.inc.php` (every option is explained in `config.inc.php.dist`).

| Option | Default | |
|---|---|---|
| `pwa_app_name`, `pwa_app_short_name` | product name, «Webmail» | name of the app |
| `pwa_app_icons` | empty | folder with your own icons |
| `pwa_app_theme` | `'base'` | theme of the server: icons and colours of the app |
| `pwa_app_theme_choice` | `true` | each user may pick another one |
| `pwa_app_install_hint`, `pwa_app_back_button` | `true` | |
| `pwa_app_share`, `pwa_app_mailto` | `false` | share from other apps, mail links |
| `pwa_app_device_login` | `false` | sign in with a device password |

## Visual themes

A theme is colours, style and icons, with no code. Two come with it:

- **Same as the webmail** (`base`).
- **Outlook Fluent (orange)** (`fluent`): for the skin [si_outlook_fluent](https://github.com/siensis/siOutlook).
  The install notice takes the accent colour you have chosen, light or dark; the icons are orange. On
  phones it hides the skin's "New mail" button, which lands on the header of an open message: the
  round button of the list is still there to write.

Each user picks one in Settings → Preferences → User Interface → Phone app. To make a new one:
[themes/README.md](plugins/pwa_app/themes/README.md).

## Signing in with a device password

For servers where each phone or mail program has its own password (Dovecot passwd-file), different
from the mailbox one, which is only accepted from the webmail.

**Read this first**: turned on, the password of an «app» device opens a webmail session from anywhere
**without the second factor**, and the installed app stays signed in. Treat it as you treat the phone:
if the phone is lost, remove that device on the server.

The browser of a device session never holds Roundcube's session cookie, only one that the plugin
understands: without the plugin the session is not accepted. Remove it with `install.sh --remove`, which
also ends those sessions (Roundcube's `login` task does not check its own cookie, so after removing the
files by hand, delete the sessions too). Other tasks, such as a calendar, stay closed unless listed in
`pwa_app_device_tasks`.

What such a session cannot do: change the second factor, passwords, filters, identities or the webmail
settings that protect the account. The plugins `identity_switch`,
`managesieve`, `password` and `enigma` do not run in it. `identity_switch` needs one more thing: in the
list of plugins, `pwa_app` must come before it (`install.sh` puts it there), or device sign-in stays off.
Otherwise `identity_switch` could keep a device password as if it were the mailbox's.

**More than one mailbox in the app.** In the installed app, where the address was (above the folders, or in the top bar with some skins)
there is a list: change mailbox, add one, or take one out. Each mailbox signs in with the password of its
own «app» device, and a change ends the session and signs in to the other one. Up to 5 mailboxes, in the
same encrypted cookie. A device removed on the server takes only its own mailbox out of the app; signing
out takes them all out. There is no new-mail notice for a mailbox that is not on screen.

How it works:

1. Devices are named `mailbox_app@domain` or `mailbox_app-something@domain`. Other device names cannot use the webmail.
2. The mail server must accept those devices from **one extra local address** (`127.0.0.2`) that only
   these sessions use. In the passwd-file:

   ```
   anna_app-phone@example.com:{SCHEME}hash::::::user=anna@example.com allow_nets=127.0.0.2/32,…
   ```

   Keep `127.0.0.2` **out** of the lines of other devices and of the mailbox password.
3. Set `$config['pwa_app_device_login'] = true;`.
4. The mailbox must have signed in to the webmail at least once: a device never creates an account.

The device password is checked by the mail server at every request: remove the device and the app is
out at once (with `auth_cache_size = 0`). If the app is closed for a while, the password comes back
from a cookie of the phone, encrypted with a key that only the server has (AES-256-GCM, `HttpOnly`,
`Secure`, `SameSite=Lax`, 30 days from the last time). Signing out deletes that cookie from the phone, but a copy
somebody took earlier keeps working until it expires or **the device is removed on the server**.

**[Step by step, with Dovecot 2.4](docs/device-login.md)**: every command, how to check it and how to undo it.

Tried with Dovecot 2.3 and 2.4.2.

## Security of the public files

The manifest, the service worker, the offline page and the icons answer before sign-in. They set no
cookie, create no session, accept only `GET` and `HEAD`, and carry a strict Content Security Policy.
See [SECURITY.md](SECURITY.md).

## Tests

In a disposable machine or container, never on a real server:

```sh
sudo tests/lab.sh /path/to/a/complete/roundcube
python3 tests/test_pwa.py http://localhost:8088 /tmp/shots
python3 tests/test_device.py
python3 tests/test_review.py /path/to/the/lab/roundcube
python3 tests/test_accounts.py http://localhost:8088 /path/to/the/lab/roundcube
python3 tests/test_reopen.py
```

They need Dovecot 2.3, PHP with SQLite, and Playwright with Chromium.

## License

GPL-3.0-or-later.
