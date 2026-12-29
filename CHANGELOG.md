# Changelog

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
