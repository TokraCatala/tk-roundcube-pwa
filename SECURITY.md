# Security

This is a test version: tried in a lab and on one live server, without an outside audit. Themes (`plugins/pwa_app/themes/`) are style sheets
and pictures without code; one from somebody else can still restyle the page, so read it first.

Please report a problem in private, with the "Report a vulnerability" button in the repository's
Security tab, not in a public issue.

## Design

- Nothing of the mail is stored on the device: the service worker keeps only the offline page and the icon.
- Files served before sign-in set no cookie and create no session; `GET`/`HEAD` only; strict CSP,
  `nosniff`, no framing, no referrer. Icons are only real PNG files of at most 1 MB, never links.
- Everything that adds surface (`share`, `mailto`, device sign-in) is off by default.
- Device sign-in: the password is checked by the mail server at every request; the session is limited by
  an allow list of tasks; the "stay signed in" cookie is AES-256-GCM, `HttpOnly`, `Secure`,
  `SameSite=Lax`; a failed attempt is logged like any failed sign-in (for Fail2Ban). A device session
  is bound to the plugin: the browser never gets Roundcube's session cookie.
- A device session signs in with its own password at every connection to the mail server, whatever
  another plugin chose. `identity_switch`, `managesieve`, `password` and `enigma` do not run in it.
- With several mailboxes in the app, their device passwords are kept together in the "stay signed in"
  cookie. A change is a POST of the app's own page with the session token; it ends the session, and the
  next request signs in to the other mailbox. Only addresses and device names reach the page.

## Known limits

- Device sign-in skips the second factor by design.
- Whoever obtains an «app» device password can use it from anywhere until the device is removed.
- A phone with several mailboxes in the app gives access to all of them: if it is lost, remove the «app»
  device of each one.
- The «stay signed in» cookie is not kept on the server: a copy of it stays valid after signing out,
  until it expires or the device is removed.
- If the plugin's files are removed by hand, Roundcube's `login` task, which checks no session cookie,
  can still be used by an open device session until it expires: use `install.sh --remove`.
- A plugin that opens mail connections of its own, not through Roundcube's hooks, is outside these limits,
  and so is one that keeps the password of a session for later, as `identity_switch` does (that one is
  turned off). Check yours before turning device sign-in on.
