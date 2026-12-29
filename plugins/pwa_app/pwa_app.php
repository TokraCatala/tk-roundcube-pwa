<?php

/**
 * pwa_app: installs the webmail on a phone or a computer as an app (PWA),
 * with its own icon and full screen, without any app store.
 *
 * It keeps no data and never stores mail on the device: the service worker
 * only keeps the "no connection" page and the icon. The files it serves before
 * sign-in set no cookie, create no session and allow nothing but themselves.
 *
 * @license GPL-3.0-or-later
 */
class pwa_app extends rcube_plugin
{
    public const VERSION = '0.3.1';

    private const THEME_NAME = '/^[a-z0-9][a-z0-9_-]{0,31}$/';

    private const ICONS = [
        'icon-192.png' => 192,
        'icon-512.png' => 512,
        'maskable-512.png' => 512,
        'apple-180.png' => 180,
    ];

    private $rc;
    private $device;
    private $csp = "default-src 'none'";
    private $themes;

    public function init()
    {
        $this->rc = rcmail::get_instance();
        $this->load_config('config.inc.php.dist');
        $this->load_config();
        require_once __DIR__ . '/lib/pwa_app_device.php';
        $this->device = new pwa_app_device($this->rc);
        if (!empty($_SESSION['pwa_app_device'])) {
            // before they start: see pwa_app_device
            $this->device->leave_out($this->api);
        }
        $this->add_hook('startup', [$this, 'startup']);
        $this->add_hook('render_page', [$this, 'render_page']);
        $this->add_hook('preferences_list', [$this, 'preferences_list']);
        $this->add_hook('preferences_save', [$this, 'preferences_save']);

        if ($this->rc->output->type == 'html') {
            // the app itself lives in the main page; a message, inside a frame, only
            // needs the styles
            if (empty($_REQUEST['_framed'])) {
                $this->add_texts('localization/', true);
                $this->head();
                $this->include_script('pwa_app.js');
            }
            $this->include_stylesheet('pwa_app.css');
        }
    }

    /**
     * The error pages start from an empty page: they need the script again,
     * or there is no button to get out of them.
     */
    public function render_page($args)
    {
        if (in_array($args['template'], ['error', 'messageerror'], true)) {
            $this->add_texts('localization/', true);
            $this->include_script('pwa_app.js');
            $this->include_stylesheet('pwa_app.css');
        }

        return $args;
    }

    /**
     * The files of the app, and the "share to" entry. They answer before
     * anybody has signed in, so they must never contain anything private.
     */
    public function startup($args)
    {
        $what = isset($_GET['_pwa']) && is_string($_GET['_pwa']) ? $_GET['_pwa'] : '';

        if ($what !== '' && !in_array($_SERVER['REQUEST_METHOD'] ?? '', ['GET', 'HEAD'], true)) {
            http_response_code(405);
            header('Allow: GET, HEAD');
            $this->send('text/plain', 'Method not allowed', 'no-store');
        }

        if ($what === 'manifest') {
            $this->send('application/manifest+json', json_encode($this->manifest(), JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE), 'no-cache');
        } elseif ($what === 'sw') {
            $this->csp = "default-src 'none'; connect-src 'self'";
            $this->send('text/javascript; charset=utf-8', $this->service_worker(), 'no-cache');
        } elseif ($what === 'offline') {
            $this->add_texts('localization/');
            $this->send('text/html; charset=utf-8', $this->offline_page(), 'no-cache');
        } elseif ($what === 'icon') {
            $this->send_icon(isset($_GET['_file']) && is_string($_GET['_file']) ? $_GET['_file'] : '');
        } elseif ($this->rc->config->get('pwa_app_share') === true
            && ($_SERVER['HTTP_SEC_FETCH_SITE'] ?? '') !== 'cross-site'
            && (isset($_GET['_pwa_text']) || isset($_GET['_pwa_url']) || isset($_GET['_pwa_title']))
        ) {
            $this->redirect_share();
        }

        return $this->device->startup($this, $args);
    }

    private function head()
    {
        $q = static function ($s) {
            return rcube::Q($s);
        };

        $this->rc->output->add_header(implode("\n", [
            '<link rel="manifest" href="./?_task=login&amp;_pwa=manifest">',
            '<link rel="apple-touch-icon" href="' . $q($this->icon_url('apple-180.png')) . '">',
            '<meta name="mobile-web-app-capable" content="yes">',
            '<meta name="apple-mobile-web-app-capable" content="yes">',
            '<meta name="apple-mobile-web-app-title" content="' . $q($this->short_name()) . '">',
        ]));

        // the theme: a class for its rules, the colour of the bar and its own style sheet
        $theme = $this->theme();
        $this->rc->output->set_env('pwa_app_theme', $theme);
        $this->rc->output->set_env('pwa_app_color', $this->color('theme_color', '', $theme));
        $this->rc->output->set_env('pwa_app_color_dark', $this->color('theme_color_dark', '', $theme));
        if ($theme !== '' && $this->is_own_file($css = "themes/{$theme}/app.css")) {
            $this->include_stylesheet($css);
        }

        $this->rc->output->set_env('pwa_app_back', (bool) $this->rc->config->get('pwa_app_back_button', true));
        $this->rc->output->set_env('pwa_app_hint', (bool) $this->rc->config->get('pwa_app_install_hint', true));
        $this->rc->output->set_env('pwa_app_name', $this->short_name());
        $this->rc->output->set_env('pwa_app_device', $this->device->enabled());

        if ($this->device->enabled()) {
            $this->accounts_env();
            if (($_GET['_pwa_add'] ?? '') === 'name') {
                $this->rc->output->show_message('pwa_app.devicename', 'warning');
            } elseif (isset($_GET['_pwa_failed'])) {
                $this->rc->output->show_message('pwa_app.devicefailed', 'warning');
            } elseif (isset($_GET['_pwa_denied'])) {
                $this->rc->output->show_message('pwa_app.devicedenied', 'notice');
            }
        }
    }

    // The mailboxes kept in the app: the switcher in the mail, and on the sign-in
    // page the way back to them. Only their addresses go to the page
    private function accounts_env()
    {
        $current = (string) ($_SESSION['pwa_app_device'] ?? '');

        if ($current !== '' && $this->rc->task === 'mail') {
            $accounts = $this->device->accounts();
            if (in_array($current, array_column($accounts, 'id'), true)) {
                $this->rc->output->set_env('pwa_app_accounts', $accounts);
                $this->rc->output->set_env('pwa_app_account', $current);
            }
        } elseif ($current === '' && $this->rc->task === 'login' && $this->device->accounts()) {
            $this->rc->output->set_env('pwa_app_saved', true);
            $this->rc->output->set_env('pwa_app_adding', isset($_GET['_pwa_add']));
        }
    }

    private function name()
    {
        return (string) ($this->rc->config->get('pwa_app_name') ?: $this->rc->config->get('product_name', 'Webmail'));
    }

    private function short_name()
    {
        return (string) ($this->rc->config->get('pwa_app_short_name') ?: 'Webmail');
    }

    // --- themes: a folder in themes/ with theme.json and, if wanted, app.css and icons/.
    // Only colours, style and pictures: a theme runs no code

    private function themes()
    {
        if ($this->themes === null) {
            $this->themes = [];
            foreach (glob(__DIR__ . '/themes/*/theme.json') ?: [] as $file) {
                $name = basename(dirname($file));
                if (preg_match(self::THEME_NAME, $name) && !is_link($file) && filesize($file) <= 16384
                    && is_array($data = json_decode((string) file_get_contents($file), true))
                ) {
                    $this->themes[$name] = $data;
                }
            }
            ksort($this->themes);
        }

        return $this->themes;
    }

    /** May each user pick one in Settings? */
    private function choice()
    {
        return $this->rc->config->get('pwa_app_theme_choice', true) === true
            && !in_array('pwa_app_user_theme', (array) $this->rc->config->get('dont_override', []));
    }

    /**
     * The theme in use. What is served before signing in (icons, the screen while
     * it opens, the offline page) always follows the server's one.
     */
    private function theme($public = false)
    {
        $themes = $this->themes();
        $name = !$public && $this->choice() ? (string) $this->rc->config->get('pwa_app_user_theme') : '';

        if (!isset($themes[$name])) {
            $name = (string) $this->rc->config->get('pwa_app_theme', 'base');
        }

        return isset($themes[$name]) ? $name : '';
    }

    private function theme_label($name)
    {
        $label = $this->themes()[$name]['name'] ?? $name;

        if (is_array($label)) {
            $label = $label[$_SESSION['language'] ?? ''] ?? $label['en_US'] ?? reset($label);
        }

        return is_string($label) && $label !== '' ? $label : $name;
    }

    private function color($key, $default, $theme = null)
    {
        $color = (string) ($this->themes()[$theme ?? $this->theme(true)][$key] ?? '');

        return preg_match('/^#[0-9a-f]{6}$/i', $color) ? $color : $default;
    }

    // A file of the plugin that is what it says: not a link to somewhere else
    private function is_own_file($file)
    {
        $path = __DIR__ . "/{$file}";

        return is_file($path) && !is_link($path) && strpos((string) realpath($path), realpath(__DIR__) . '/') === 0;
    }

    public function preferences_list($args)
    {
        if ($args['section'] !== 'general' || !$this->choice() || count($this->themes()) < 2) {
            return $args;
        }

        $this->add_texts('localization/');
        $select = new html_select(['name' => '_pwa_app_theme', 'id' => 'rcmfd_pwa_app_theme', 'class' => 'custom-select']);
        foreach (array_keys($this->themes()) as $name) {
            $select->add($this->theme_label($name), $name);
        }

        $args['blocks']['pwa_app'] = [
            'name' => rcube::Q($this->gettext('appblock')),
            'options' => ['pwa_app_theme' => [
                'title' => html::label('rcmfd_pwa_app_theme', rcube::Q($this->gettext('theme'))),
                'content' => $select->show($this->theme()),
            ]],
        ];

        return $args;
    }

    public function preferences_save($args)
    {
        if ($args['section'] !== 'general' || !$this->choice()) {
            return $args;
        }

        $name = rcube_utils::get_input_string('_pwa_app_theme', rcube_utils::INPUT_POST);

        if (isset($this->themes()[$name])) {
            // the whole page has to be drawn again
            if ($name !== $this->theme()) {
                $this->rc->output->command('reload', 500);
            }
            $args['prefs']['pwa_app_user_theme'] = $name;
        }

        return $args;
    }

    private function icon_path($file)
    {
        $dir = (string) $this->rc->config->get('pwa_app_icons');

        if ($dir !== '' && $this->is_png(rtrim($dir, '/') . "/{$file}")) {
            return rtrim($dir, '/') . "/{$file}";
        }

        $theme = $this->theme(true);
        if ($theme !== '' && $this->is_png(__DIR__ . "/themes/{$theme}/icons/{$file}")) {
            return __DIR__ . "/themes/{$theme}/icons/{$file}";
        }

        return __DIR__ . "/icons/{$file}";
    }

    // Only a real, small PNG file goes out: never a link to something else
    private function is_png($path)
    {
        return !is_link($path) && is_file($path) && is_readable($path) && filesize($path) <= 1048576
            && file_get_contents($path, false, null, 0, 8) === "\x89PNG\r\n\x1a\n";
    }

    private function icon_url($file)
    {
        // the date in the address makes phones fetch a new icon
        return './?_task=login&_pwa=icon&_file=' . $file . '&_v=' . (int) @filemtime($this->icon_path($file));
    }

    private function manifest()
    {
        $this->add_texts('localization/');

        $icon = function ($file, $purpose = 'any') {
            $size = self::ICONS[$file];

            return ['src' => $this->icon_url($file), 'sizes' => "{$size}x{$size}", 'type' => 'image/png', 'purpose' => $purpose];
        };

        $shortcut = function ($label, $url) use ($icon) {
            return ['name' => $this->gettext($label), 'url' => $url, 'icons' => [$icon('icon-192.png')]];
        };

        $manifest = [
            'id' => './',
            'name' => $this->name(),
            'short_name' => $this->short_name(),
            'start_url' => './',
            'scope' => './',
            'display' => 'standalone',
            'theme_color' => $this->color('theme_color', '#f4f4f4'),
            'background_color' => $this->color('background_color', '#ffffff'),
            'icons' => [$icon('icon-192.png'), $icon('icon-512.png'), $icon('maskable-512.png', 'maskable')],
            'shortcuts' => [
                $shortcut('compose', './?_task=mail&_action=compose'),
                $shortcut('contacts', './?_task=addressbook'),
            ],
        ];

        // Both are off unless asked for: less to attack
        if ($this->rc->config->get('pwa_app_share') === true) {
            $manifest['share_target'] = [
                'action' => './',
                'method' => 'GET',
                'enctype' => 'application/x-www-form-urlencoded',
                'params' => ['title' => '_pwa_title', 'text' => '_pwa_text', 'url' => '_pwa_url'],
            ];
        }
        if ($this->rc->config->get('pwa_app_mailto') === true) {
            $manifest['protocol_handlers'] = [
                ['protocol' => 'mailto', 'url' => './?_task=mail&_action=compose&_to=%s'],
            ];
        }

        return $manifest;
    }

    /**
     * Text or a link shared from another app opens a new message. The "share
     * target" replaces the query string, so it is recognised by its fields.
     */
    private function redirect_share()
    {
        // no control characters; line breaks only in the text of the message
        $get = static function ($key) {
            $value = isset($_GET[$key]) && is_string($_GET[$key]) ? mb_substr($_GET[$key], 0, 4000) : '';

            return (string) preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/', '', $value);
        };

        $subject = trim((string) preg_replace('/[\r\n\t]+/', ' ', $get('_pwa_title')));
        $body = trim($get('_pwa_text') . "\n" . $get('_pwa_url'));

        header('Location: ./?' . http_build_query([
            '_task' => 'mail',
            '_action' => 'compose',
            '_subject' => $subject,
            '_body' => $body,
        ]), true, 303);
        exit;
    }

    private function service_worker()
    {
        $offline = json_encode('./?_task=login&_pwa=offline', JSON_UNESCAPED_SLASHES);
        $icon = json_encode($this->icon_url('icon-192.png'), JSON_UNESCAPED_SLASHES);
        $theme = json_encode($this->themes()[$this->theme(true)] ?? null);
        $cache = 'pwa_app-' . self::VERSION . '-' . substr(md5($icon . $this->name() . $theme), 0, 8);

        return <<<JS
            // pwa_app: only the "no connection" page and the icon are kept. No mail, ever.
            const CACHE = '{$cache}', OFFLINE = {$offline}, ICON = {$icon};

            self.addEventListener('install', event => {
                event.waitUntil(caches.open(CACHE).then(c => c.addAll([OFFLINE, ICON])).then(() => self.skipWaiting()));
            });

            self.addEventListener('activate', event => {
                event.waitUntil(caches.keys()
                    .then(keys => Promise.all(keys.filter(k => k.startsWith('pwa_app-') && k !== CACHE).map(k => caches.delete(k))))
                    .then(() => self.clients.claim()));
            });

            self.addEventListener('fetch', event => {
                const request = event.request;
                if (request.method !== 'GET') return;
                if (request.mode === 'navigate') {
                    // a server that answers "I cannot now" leaves a page with nothing to tap
                    event.respondWith(fetch(request).then(
                        answer => [502, 503, 504].includes(answer.status)
                            ? caches.match(OFFLINE).then(page => page || answer) : answer,
                        () => caches.match(OFFLINE)));
                } else if (request.url === new URL(ICON, self.location).href) {
                    event.respondWith(fetch(request).catch(() => caches.match(ICON)));
                }
            });

            JS;
    }

    private function offline_page()
    {
        $q = static function ($s) {
            return rcube::Q($s);
        };

        $css = 'body{font:17px/1.5 system-ui,sans-serif;margin:0;min-height:100vh;display:flex;align-items:center;'
            . 'justify-content:center;text-align:center;background:#fff;color:#2c363a}main{padding:24px;max-width:22em}'
            . 'img{width:96px;height:96px}a{display:inline-block;margin-top:16px;padding:12px 28px;border-radius:8px;'
            . 'background:' . $this->color('button_color', '#1a5fb4') . ';color:#fff;text-decoration:none}'
            . '@media(prefers-color-scheme:dark){body{background:#161b1d;color:#c5d1d3}}';

        // no scripts at all, and only this exact style and our own icon
        $this->csp = "default-src 'none'; img-src 'self'; style-src 'sha256-" . base64_encode(hash('sha256', $css, true)) . "'";

        return '<!DOCTYPE html><html><head><meta charset="utf-8">'
            . '<meta name="viewport" content="width=device-width, initial-scale=1">'
            . '<title>' . $q($this->gettext('offlinetitle')) . '</title>'
            . '<style>' . $css . '</style></head><body><main>'
            . '<img src="' . $q($this->icon_url('icon-192.png')) . '" alt="">'
            . '<h1>' . $q($this->gettext('offlinetitle')) . '</h1>'
            . '<p>' . $q($this->gettext('offlinetext')) . '</p>'
            . '<a href="">' . $q($this->gettext('retry')) . '</a>'
            . '</main></body></html>';
    }

    private function send_icon($file)
    {
        if (!isset(self::ICONS[$file])) {
            http_response_code(404);
            $this->send('text/plain', 'Not found', 'no-store');
        }

        $this->send('image/png', (string) file_get_contents($this->icon_path($file)), 'public, max-age=604800');
    }

    /**
     * Sends a public file and stops: no cookie, no session kept, strict headers.
     */
    private function send($type, $body, $cache)
    {
        while (ob_get_level()) {
            ob_end_clean();
        }

        // Roundcube has already started a session: it is not saved, and its cookie not sent
        if ($this->rc->session) {
            $this->rc->session->nowrite = true;
        }

        foreach (['Set-Cookie', 'Expires', 'Pragma', 'Last-Modified', 'X-Powered-By'] as $header) {
            header_remove($header);
        }

        header("Content-Type: {$type}");
        header("Cache-Control: {$cache}");
        header("Content-Security-Policy: {$this->csp}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'");
        header('X-Content-Type-Options: nosniff');
        header('X-Frame-Options: DENY');
        header('Referrer-Policy: no-referrer');
        header('Cross-Origin-Resource-Policy: same-origin');
        if (rcube_utils::https_check()) {
            header('Strict-Transport-Security: max-age=31536000');
        }
        echo $body;
        exit;
    }
}
