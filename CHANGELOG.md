# Changelog

## 0.3.1 — 30 December 2026 (test version)

- On Android the app asked for the password every time it was closed. Android opens an installed app as a
  visit from another site, and the "stay signed in" cookie was `SameSite=Strict`: it was not sent. Now it
  is `Lax`. The first time after updating, sign in once more.
- A link from another site cannot choose the mailbox, nor make the app forget the mailboxes.
- New guide, [docs/device-login.md](docs/device-login.md): staying signed in with Dovecot 2.4, step by step.

## 0.3.0 — 29 December 2026 (test version)

Several mailboxes in the installed app.

- Where the address was, above the folders, there is now a list: change from one mailbox to another, add
  one, or take one out. Each mailbox signs in with its own device password; `identity_switch` stays off
  in device sessions.
- A change ends the session and signs in to the other mailbox from nothing, as opening the app does.
- A removed device, or a refused password, takes only its own mailbox out of the app; signing out takes
  them all out.
- Up to 5 mailboxes, kept in the same encrypted cookie. A sign-in kept by 0.2 is carried over.

## 0.2.2 — 29 December 2026 (test version)

Fixes from an independent review of device sign-in.

- A device session now works only while the plugin runs: the browser gets a session cookie that only
  the plugin understands, never Roundcube's own. Before, removing or disabling the plugin left open
  device sessions with no limits at all.
- `install.sh --remove` turns device sign-in off and ends the open device sessions first.
- Signing out after the session had expired left the saved sign-in on the phone.
- The saved sign-in is deleted only when the mail server refuses the password or the mailbox is gone,
  not when the server is down or the mailbox is locked for a while.
- A sign-in for a mailbox that does not exist takes as long as a wrong password.
- **Changed default** for device names: only `app` and `app-…`. Before, a name like `apple` also
  matched. `install.sh` updates the old default; a pattern of your own is kept.
- The app's shortcuts (new message, contacts) work after signing in again from the saved sign-in.
- `install.sh` keeps plugins that guard the second factor ahead of `pwa_app`, and swaps the new
  files in at once.
- With `identity_switch`, a device could not get in: once the account had saved its password, the
  session was opened with the password of the mailbox. `identity_switch`, `managesieve`, `password` and
  `enigma` no longer run in device sessions, and every connection uses the device's own password. This
  also stops `identity_switch` from keeping a device password as the mailbox's; for that, `pwa_app` must
  come before it in the list of plugins (`install.sh` puts it there).
- In a device session, the Settings page showed an error every minute, and saved replies could not be
  put into a message.
- A link from another site no longer ends a device session, and a sign-out link without the request
  token no longer forgets the device.
- The certificate of a mail server reached by TLS is checked against its configured name.
- `install.sh` leaves the configuration alone if the closing line of its block is missing.

## 0.2.1 — 29 December 2026 (test version)

A review of the whole plugin.

- The phone's "back" was rewritten. It closes one thing each time (dialog, menu, search options,
  message, folders) with no dead presses, and never holds you in a screen. It uses the browser's
  close watchers (Android); without them (Safari) it keeps steps in the history as before.
  Before, the first screen of the settings could not be left with "back", and opening a menu over
  a message could close the message.
- Android: the message can be zoomed with two fingers again.
- Screen readers: names for the new-message text, the recipient fields and the round buttons.
- Attachments: sizes in a darker grey, a wider arrow for their options.
- The offline page also shows when the server answers 502, 503 or 504.
- Device password: a failed sign-in now runs the `login_failed` hook, so it is logged like any other.
- Installer: run as root with plugins owned by root, the settings file (it holds a key) is no longer
  readable by every user of the machine.

## 0.2.0 — 29 December 2026 (test version)

- Phones: a cross to leave a new message.
- Phone: pages with no way out ("About", errors) get a "Back to mail" bar; the icon buttons have a name for screen readers; the phone's "back" closes the open menu.
- Contrast fixes for si_outlook_fluent: the cross of the phone menu, and in dark mode the round buttons and notices.
- Visual themes: folders with colours, style and icons; each user picks one in Settings.
- Theme "Outlook Fluent" for the skin si_outlook_fluent.
- The install notice only shows on the sign-in page and the list of messages, above the "new message"
  button.
- Works together with identity_switch, and with per-server TLS options of the mail server.

## 0.1.0 — 29 December 2026

First version: installable app, back button, offline page, "send later" button on phones, optional
share and `mailto:`, optional device password sign-in, installer, tests.
