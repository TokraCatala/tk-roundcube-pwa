# Security

This is a test version that has only run in a lab. Themes (`plugins/pwa_app/themes/`) are style sheets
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
  `SameSite=Strict`; a failed attempt is logged like any failed sign-in (for Fail2Ban).

## Known limits

- Device sign-in skips the second factor by design.
- Whoever obtains an «app» device password can use it from anywhere until the device is removed.
- A plugin that opens mail connections of its own, not through Roundcube's hooks, is outside these limits.
  Check yours before turning device sign-in on.
