<?php

/**
 * Signing in to the webmail with a device password, as a mail app does: no
 * phone code, and the installed app stays signed in. OFF unless turned on.
 *
 * The mail server must accept device passwords from one extra local address
 * (pwa_app_device_from) that only these sessions use. The ordinary webmail
 * keeps coming from 127.0.0.1, so device passwords stay refused there.
 *
 * The device password is checked by the mail server at every request: remove
 * the device and its app is out at once.
 *
 * A device session only works while this plugin runs: the browser never gets
 * Roundcube's own session cookie, but one that only the plugin understands.
 * Without the plugin, Roundcube does not accept the session.
 *
 * A device session signs in with its own password at every connection. Plugins
 * that keep or use the password of the mailbox do not run in it.
 *
 * The app can keep several mailboxes, each with its own device password, and go
 * from one to another: every change is a new sign-in to that mailbox.
 *
 * @license GPL-3.0-or-later
 */
class pwa_app_device
{
    public const COOKIE = 'pwa_app_device';
    // instead of Roundcube's session cookie, in device sessions
    public const SESSION_COOKIE = 'pwa_app_session';
    private const CIPHER = 'aes-256-gcm';
    // mailboxes kept in one browser
    private const MAX_ACCOUNTS = 5;

    // A device session is for reading and writing mail. Nothing that changes how
    // the account is protected, and no other account.
    private const TASKS = ['mail', 'addressbook', 'utils', 'login', 'logout'];
    private const SETTINGS = ['', 'preferences', 'edit-prefs', 'save-prefs', 'folders', 'edit-folder',
        'save-folder', 'rename-folder', 'delete-folder', 'folder-size', 'subscribe', 'unsubscribe', 'purge',
        // put a saved reply into a message, and what every page calls on its own
        'response-get', 'keep-alive', 'refresh', 'save-pref'];
    private const NEVER = '/ident\w*_?switch|twofactor|password|managesieve|enigma/i';
    // Plugins that stay off in a device session. identity_switch keeps the password of
    // a session as the mailbox's own, and signs in with the one it kept; the others
    // only lead to pages that a device session cannot open
    private const OFF = ['identity_switch', 'managesieve', 'password', 'enigma'];

    private $rc;
    private $device = '';
    private $saved = false; // the kept sign-ins, once read: null if there are none

    public function __construct($rc)
    {
        $this->rc = $rc;
    }

    /** The device name of this session, or an empty string */
    public function current()
    {
        return $this->device !== '' ? $this->device : (string) ($_SESSION['pwa_app_device'] ?? '');
    }

    public function enabled()
    {
        return $this->rc->config->get('pwa_app_device_login') === true && $this->key() !== null
            && $this->before_identity_switch();
    }

    /** Called before they start, so it only works on those listed after pwa_app */
    public function leave_out($api)
    {
        foreach (self::OFF as $name) {
            if ($plugin = $api->get_plugin($name)) {
                $plugin->task = 'pwa_app_off'; // no task has this name
            }
        }
    }

    // Started first, identity_switch would keep the password of a device as the
    // password of the mailbox, and the ordinary webmail would stop opening it
    private function before_identity_switch()
    {
        $list = $this->rc->plugins->loaded_plugins();
        $other = array_search('identity_switch', $list, true);

        return $other === false || $other > array_search('pwa_app', $list, true);
    }

    /**
     * Runs before Roundcube does anything with the request.
     */
    public function startup($plugin, $args)
    {
        // after every plugin has started, so that nobody changes these afterwards
        $plugin->add_hook('storage_connect', [$this, 'storage_connect']);
        $plugin->add_hook('smtp_connect', [$this, 'smtp_connect']);

        $task = (string) $args['task'];
        $action = (string) $args['action'];

        if (!empty($_SESSION['pwa_app_device'])) {
            if (!$this->enabled()) {
                $this->leave();
            } elseif (!$this->unlock()) {
                // the session cookie alone is not enough: sign in again from the
                // saved sign-in, if this browser has one
                $this->rc->kill_session();
                $this->go('./');
            } elseif ($task === 'logout') {
                // a real sign-out forgets the device, not a link from somewhere else
                if ($this->rc->check_request(rcube_utils::INPUT_GET | rcube_utils::INPUT_POST)) {
                    $this->forget();
                }
            } elseif ($task === 'mail' && $action === 'plugin.pwa_app_account') {
                // before connecting: leaving a mailbox must work when its device is gone
                $this->change_account();
            } elseif (!$this->rc->storage_connect()) {
                // the device is gone (or the mail server is down): show nothing
                if ($this->rc->storage->get_error_code() === rcube_imap_generic::ERROR_NO) {
                    $this->drop($_SESSION['pwa_app_device']);
                }
                $this->rc->kill_session();
                $this->rc->output->redirect(['_task' => 'login', '_pwa_failed' => 1]);
            } elseif (!$this->allowed($task, $action)) {
                $this->deny();
            }

            return $args;
        }

        if (!empty($_SESSION['user_id']) || !$this->enabled()) {
            if ($task === 'login' && $action === 'login' && !$this->before_identity_switch()
                && $this->rc->config->get('pwa_app_device_login') === true
                && $this->device_name(rcube_utils::get_input_string('_user', rcube_utils::INPUT_POST)) !== ''
            ) {
                rcube::raise_error('pwa_app: no sign-in with a device password until pwa_app is before'
                    . ' identity_switch in the list of plugins', true, false);
            }

            return $args;
        }

        // signing out once the session is gone: Roundcube calls it "login" by now
        if (rcube_utils::get_input_string('_task', rcube_utils::INPUT_GPC) === 'logout') {
            if (!$this->from_elsewhere()) {
                $this->forget();
            }

            return $args;
        }

        if ($task === 'login' && $action === 'login') {
            // one more mailbox for the app, from its switcher
            $adding = !empty($_POST['_pwa_add']) && $this->saved() !== null;
            $name = $this->device_name(rcube_utils::get_input_string('_user', rcube_utils::INPUT_POST));
            if ($name === '' && $adding) {
                $this->go('./?_task=login&_pwa_add=name');
            }
            if ($name === '' || empty($_SESSION['temp']) || !$this->rc->check_request()) {
                return $args; // an ordinary sign-in: Roundcube's own job
            }
            $pass = rcube_utils::get_input_string('_pass', rcube_utils::INPUT_POST, true,
                $this->rc->config->get('password_charset', 'UTF-8'));
            $this->sign_in($name, $pass, $adding || !empty($_POST['_pwa_keep']), './?_task=mail',
                $adding ? 'add' : 'form');
        } elseif (($_SERVER['REQUEST_METHOD'] ?? '') === 'GET' && !isset($_GET['_remote']) && !isset($_GET['_framed'])
            && isset($_COOKIE[self::COOKIE]) && !isset($_GET['_pwa_failed']) && !isset($_GET['_pwa_add'])
        ) {
            $saved = $this->saved();
            if ($saved === null) {
                $this->forget();
            } else {
                // the mailbox the switcher asked for, or the last one used
                $who = $this->from_elsewhere() ? null : ($_GET['_pwa_account'] ?? null);
                $who = is_string($who) && isset($saved['a'][$who]) ? $who : $saved['c'];
                $this->sign_in($who, $saved['a'][$who], true, $this->wanted(), 'saved');
            }
        }

        return $args;
    }

    /**
     * The switcher of the app: another of the kept mailboxes, one more, or one less.
     * Only the app's own form, and only where sign-ins are kept. The session ends
     * here, and the next request signs in from nothing, as opening the app does.
     */
    private function change_account()
    {
        $current = (string) $_SESSION['pwa_app_device'];
        $list = $this->saved()['a'] ?? [];

        if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' || !$this->rc->check_request(rcube_utils::INPUT_POST)
            || !isset($list[$current])
        ) {
            $this->go('./?_task=mail');
        }

        $what = rcube_utils::get_input_string('_do', rcube_utils::INPUT_POST);
        $to = rcube_utils::get_input_string('_account', rcube_utils::INPUT_POST);

        if ($what === 'switch' && $to !== $current && isset($list[$to])) {
            // it becomes the current one only once it has signed in
            $next = './?_task=mail&_pwa_account=' . urlencode($to);
        } elseif ($what === 'add') {
            $next = './?_task=login&_pwa_add=1';
        } elseif ($what === 'remove' && count($list) > 1) {
            $this->drop($current);
            $next = './?_task=mail';
        } else {
            $this->go('./?_task=mail');
        }

        $this->rc->kill_session();
        $this->go($next);
    }

    /** The mailboxes kept in this browser, for the page: never their passwords */
    public function accounts()
    {
        $list = [];
        foreach (array_keys($this->saved()['a'] ?? []) as $device) {
            $list[] = ['id' => $device, 'name' => $this->address_of($device)];
        }

        return $list;
    }

    // The mailbox a device name is for, as written in the name
    private function address_of($device)
    {
        return preg_match((string) $this->rc->config->get('pwa_app_device_pattern'), $device, $m)
            ? $m[1] . ($m[2] ?? '') : $device;
    }

    /** IMAP as the device, from the address kept for device sessions */
    public function storage_connect($args)
    {
        $device = $this->current();

        if ($device === '') {
            return $args;
        }

        // whatever another plugin or setting chose: the device signs in, with its own
        // password (a master user would not even look at it)
        $args['user'] = $device;
        if (!empty($_SESSION['pwa_app_device'])) {
            $args['pass'] = $this->rc->decrypt($_SESSION['password']);
        }
        $args['auth_cid'] = $args['auth_pw'] = null;

        $args['socket_options'] = $this->from_address(
            $args['socket_options'] ?? $this->rc->config->get('imap_conn_options'),
            (string) ($_SESSION['storage_host'] ?? $args['host']), !empty($args['ssl_mode']));
        // to the same address it comes from: the server counts that as a local,
        // protected connection, as it does for 127.0.0.1
        $args['host'] = $this->address();

        return $args;
    }

    /** The same for sending: whatever another plugin chose, the device signs in */
    public function smtp_connect($args)
    {
        $device = $this->current();

        if ($device === '') {
            return $args;
        }

        $host = (string) $args['smtp_host'];
        $args['smtp_conn_options'] = $this->from_address($args['smtp_conn_options'], $host,
            (bool) preg_match('!^(ssl|tls)://!i', $host));
        $args['smtp_host'] = preg_replace('/\blocalhost\b|\b127\.0\.0\.1\b/', $this->address(), $host);
        $args['smtp_user'] = $device;
        $args['smtp_pass'] = $this->rc->decrypt($_SESSION['password']);
        $args['smtp_auth_cid'] = null;
        $args['smtp_auth_pw'] = null;

        return $args;
    }

    // $host is the one configured: TLS options kept per host are found by it, and it
    // stays the name the certificate is checked against
    private function from_address($options, $host, $secure)
    {
        $options = (array) $options;
        rcube_utils::parse_socket_options($options, $host);
        $options = (array) $options;
        if ($secure && !isset($options['ssl']['peer_name'])) {
            $options['ssl']['peer_name'] = parse_url($host, PHP_URL_HOST) ?: $host;
        }
        $options['socket']['bindto'] = $this->address() . ':0';

        return $options;
    }

    private function address()
    {
        return (string) ($this->rc->config->get('pwa_app_device_from') ?: '127.0.0.2');
    }

    private function device_name($name)
    {
        $name = mb_strtolower(trim((string) $name));
        $pattern = (string) $this->rc->config->get('pwa_app_device_pattern');

        return $pattern !== '' && preg_match($pattern, $name) ? $name : '';
    }

    /**
     * The mailbox of a device: an account that has already used the webmail.
     * A device password never creates an account.
     */
    private function mailbox($device, $host)
    {
        if (!preg_match((string) $this->rc->config->get('pwa_app_device_pattern'), $device, $m)) {
            return null;
        }

        $host = rcube_utils::parse_host($host);
        $url = parse_url($host);
        $host = $url['host'] ?? $host;

        foreach (array_unique([$m[1] . ($m[2] ?? ''), $m[1]]) as $name) {
            if ($user = rcube_user::query($name, $host)) {
                return $user->data['username'];
            }
        }

        return null;
    }

    // Where the saved sign-in goes: the places of the app's shortcuts, and no other
    private function wanted()
    {
        $get = static function ($key) {
            return isset($_GET[$key]) && is_string($_GET[$key]) ? substr($_GET[$key], 0, 4000) : '';
        };

        if ($get('_task') === 'addressbook' && $get('_action') === '') {
            return './?_task=addressbook';
        }

        $query = ['_task' => 'mail'];
        if ($get('_task') === 'mail' && $get('_action') === 'compose') {
            $query['_action'] = 'compose';
            foreach (['_to', '_subject', '_body'] as $key) {
                if ($get($key) !== '') {
                    $query[$key] = $get($key);
                }
            }
        }

        return './?' . http_build_query($query);
    }

    // $from says where the password comes from: 'form' (typed), 'add' (typed to add one
    // more mailbox) or 'saved' (kept in this browser)
    private function sign_in($device, $pass, $keep, $then = './?_task=mail', $from = 'form')
    {
        $host = $this->rc->autoselect_host();
        $mailbox = $this->mailbox($device, $host);

        $this->rc->kill_session();
        $this->device = $device;

        $asked = $mailbox !== null && $pass !== '';

        if (!$asked || !$this->rc->login($mailbox, $pass, $host)) {
            // the same line in the log as any failed sign-in, for Fail2Ban
            $error = $asked ? $this->rc->login_error() : null;
            $refused = $asked && $error === null
                && $this->rc->get_storage()->get_error_code() === rcube_imap_generic::ERROR_NO;

            // no such mailbox, or one locked for a while: the answer takes as long
            // as any other, or its time would tell which mailboxes exist
            if (!$asked || $error === rcmail::ERROR_RATE_LIMIT) {
                $this->pretend($host);
            }
            $this->device = '';
            $this->rc->log_login($device, true, $error);
            $this->rc->plugins->exec_hook('login_failed', ['code' => $error, 'host' => $host, 'user' => $device]);

            // the kept sign-in of this device goes only when it is certainly no good:
            // the mail server refused the password, or the mailbox is not there. Not
            // for a server that is down, nor for the lock that others' tries cause,
            // nor for a mistake while adding a mailbox. The others stay
            if ($from !== 'add' && ($mailbox === null || $refused)) {
                $this->drop($device);
            }
            $this->go('./?_task=login&_pwa_failed=1' . ($from === 'add' ? '&_pwa_add=1' : ''));
        }

        $_SESSION['pwa_app_device'] = $device;
        // what the second-factor plugins look for: a device password is its own factor
        $_SESSION['twofactor_gauthenticator_login'] = time() - 1;
        $_SESSION['twofactor_gauthenticator_2FA_login'] = time();

        $this->rc->session->remove('temp');
        $this->rc->session->regenerate_id(false);
        $this->rc->session->set_secret();
        // sent when Roundcube's own session cookie is: a link from elsewhere must not
        // end the session
        $this->cookie(self::SESSION_COOKIE, $this->proof(), 0);
        $this->rc->log_login($device);

        if ($keep) {
            $this->remember($device, $pass);
        }

        $this->go($then);
    }

    // What the mail server does with a wrong password, and Roundcube after it
    private function pretend($host)
    {
        [$host, $scheme, $port] = rcube_utils::parse_host_uri(rcube_utils::parse_host($host), 143, 993);
        $this->rc->get_storage()->connect(rcube_utils::idn_to_ascii($host), $this->device,
            bin2hex(random_bytes(16)), $port, in_array($scheme, ['ssl', 'imaps', 'tls']) ? $scheme : false);
        sleep(1);
    }

    // The value of the session cookie of a device: without the key, which only the
    // plugin uses, it cannot be turned into Roundcube's own
    private function proof()
    {
        return hash_hmac('sha256', (string) ($_SESSION['auth_secret'] ?? ''), $this->key());
    }

    /**
     * Checks the cookie of a device session and gives Roundcube the one it
     * expects, for this request only: it never goes to the browser.
     */
    private function unlock()
    {
        $cookie = $_COOKIE[self::SESSION_COOKIE] ?? null;

        if (empty($_SESSION['auth_secret']) || !is_string($cookie) || !hash_equals($this->proof(), $cookie)) {
            return false;
        }

        $now = (function () {
            return $this->now;
        })->call($this->rc->session);
        $name = (string) ($this->rc->config->get('session_auth_name') ?: 'roundcube_sessauth');
        $_COOKIE[$name] = $_SESSION['auth_secret'] . '-' . $now;

        return true;
    }

    private function allowed($task, $action)
    {
        if (preg_match(self::NEVER, $action) || preg_match(self::NEVER, $task)) {
            return false;
        }

        if ($task === 'settings') {
            return in_array($action, self::SETTINGS, true);
        }

        return in_array($task, self::TASKS, true)
            || in_array($task, (array) $this->rc->config->get('pwa_app_device_tasks', []), true);
    }

    private function deny()
    {
        if (isset($_REQUEST['_remote'])) {
            http_response_code(403);
            header('Content-Type: application/json');
            echo json_encode(['error' => 'device session']);
            exit;
        }

        $this->go('./?_task=mail&_pwa_denied=1');
    }

    private function leave()
    {
        $this->forget();
        $this->rc->kill_session();
        $this->go('./?_task=login');
    }

    private function go($url)
    {
        header('Location: ' . $url, true, 303);
        exit;
    }

    // --- staying signed in: the password goes, encrypted, in a cookie of the phone.
    // The key stays on the server and nothing is written there.

    private function key()
    {
        $key = base64_decode((string) $this->rc->config->get('pwa_app_key'), true);

        return $key !== false && strlen($key) === 32 ? $key : null;
    }

    // A visit that another site started. Android opens the installed app like that too
    private function from_elsewhere()
    {
        return ($_SERVER['HTTP_SEC_FETCH_SITE'] ?? '') === 'cross-site';
    }

    // Lax, not Strict: Android opens an installed app as a visit from another site, and
    // a Strict cookie stays behind. The app would ask for the password every time
    private function cookie($name, $value, $expires)
    {
        setcookie($name, $value, [
            'expires' => $expires,
            'path' => (string) ($this->rc->config->get('session_path') ?: ini_get('session.cookie_path') ?: '/'),
            'secure' => rcube_utils::https_check(),
            'httponly' => true,
            'samesite' => 'Lax',
        ]);
    }

    // Adds the sign-in of one mailbox, or renews it, and makes it the current one
    private function remember($device, $pass)
    {
        $list = $this->saved()['a'] ?? [];
        $address = $this->address_of($device);

        // one for each mailbox
        foreach (array_keys($list) as $other) {
            if ($other !== $device && $this->address_of($other) === $address) {
                unset($list[$other]);
            }
        }
        $list[$device] = $pass; // keeps its place in the list, if it was there

        while (count($list) > self::MAX_ACCOUNTS) {
            unset($list[current(array_diff(array_keys($list), [$device]))]);
        }

        $this->store($list, $device);
    }

    /** Takes one sign-in out of the kept ones: the others stay */
    private function drop($device)
    {
        $saved = $this->saved();

        if (isset($saved['a'][$device])) {
            unset($saved['a'][$device]);
            $this->store($saved['a'], $saved['c']);
        }
    }

    private function store($list, $current)
    {
        if (!$list) {
            $this->forget();

            return;
        }

        if (!isset($list[$current])) {
            $current = array_key_first($list);
        }

        $until = time() + 86400 * max(1, (int) $this->rc->config->get('pwa_app_device_days', 30));
        $iv = random_bytes(12);
        // 'd' and 'p', the current one, as up to 0.2 kept it: an earlier version of the
        // plugin finds it there and the app stays signed in
        $data = openssl_encrypt(json_encode(['a' => $list, 'd' => $current, 'p' => $list[$current], 'u' => $until]),
            self::CIPHER, $this->key(), OPENSSL_RAW_DATA, $iv, $tag, self::COOKIE);

        if ($data === false) {
            return;
        }

        $value = base64_encode($iv . $tag . $data);
        // a browser drops a cookie that is too big, and with it every sign-in
        if (strlen($value) > 3800 && count($list) > 1) {
            unset($list[current(array_diff(array_keys($list), [$current]))]);
            $this->store($list, $current);

            return;
        }

        $this->cookie(self::COOKIE, $value, $until);
        $this->saved = ['a' => $list, 'c' => $current, 'u' => $until];
    }

    private function saved()
    {
        if ($this->saved === false) {
            $this->saved = $this->read_cookie();
        }

        return $this->saved;
    }

    private function read_cookie()
    {
        $cookie = $_COOKIE[self::COOKIE] ?? null;
        $raw = is_string($cookie) ? base64_decode($cookie, true) : false;

        if ($raw === false || strlen($raw) < 29 || $this->key() === null) {
            return null;
        }

        $json = openssl_decrypt(substr($raw, 28), self::CIPHER, $this->key(), OPENSSL_RAW_DATA,
            substr($raw, 0, 12), substr($raw, 12, 16), self::COOKIE);
        $saved = $json === false ? null : json_decode($json, true);

        if (!is_array($saved) || ($saved['u'] ?? 0) <= time()) {
            return null;
        }

        // up to 0.2 there was room for one sign-in only
        if (!isset($saved['a']) && isset($saved['d'], $saved['p']) && is_string($saved['d'])) {
            $saved['a'] = [$saved['d'] => $saved['p']];
        }

        $list = [];
        foreach ((array) ($saved['a'] ?? []) as $device => $pass) {
            if (is_string($pass) && $pass !== '' && $this->device_name($device) === $device) {
                $list[$device] = $pass;
            }
        }

        if (!$list) {
            return null;
        }

        $current = $saved['d'] ?? null;

        return [
            'a' => $list,
            'c' => is_string($current) && isset($list[$current]) ? $current : array_key_first($list),
            'u' => $saved['u'],
        ];
    }

    private function forget()
    {
        $this->saved = null;
        foreach ([self::COOKIE, self::SESSION_COOKIE] as $name) {
            if (isset($_COOKIE[$name])) {
                $this->cookie($name, '', 1);
                unset($_COOKIE[$name]);
            }
        }
    }
}
