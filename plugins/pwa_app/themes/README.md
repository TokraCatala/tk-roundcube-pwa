# Themes

A theme is a folder here. It holds colours, style and pictures only: no code.

```
themes/mine/
  theme.json    needed: name and colours
  app.css       optional: loaded on top of the webmail's skin
  icons/        optional: icon-192.png, icon-512.png, maskable-512.png, apple-180.png
```

The folder name: small letters, digits, `-` and `_`.

`theme.json`, every key optional:

```json
{
    "name": {"en_US": "Mine", "ca_ES": "El meu"},
    "theme_color": "#14508c",
    "theme_color_dark": "#0e2f4f",
    "background_color": "#ffffff",
    "button_color": "#14508c"
}
```

`theme_color` is the bar of the phone, `background_color` the screen while the app opens and
`button_color` the button of the "no connection" page. Those three places and the icons follow the
server's theme (`pwa_app_theme`); inside the webmail each user can pick another one in Settings.

In `app.css`, `<html>` has the class `pwa-app-theme-mine`, plus `pwa-app-installed` in the installed
app and `dark-mode` in dark mode. Put your rules inside
`@media screen and (max-width: 768px), (display-mode: standalone) { … }` not to change the webmail on a
computer. Do not load anything from other sites.

Copy `fluent` to start. `install.sh` keeps your folders when it updates the plugin.

A theme made by somebody else is still style sheets that restyle your webmail: read `app.css` before
you install it.
