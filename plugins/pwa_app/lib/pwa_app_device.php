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
 * @license GPL-3.0-or-later
 */
class pwa_app_device
{
    public const COOKIE = 'pwa_app_device';
    private const CIPHER = 'aes-256-gcm';

    // A device session is for reading and writing mail. Nothing that changes how
    // the account is protected, and no other account.
    private const TASKS = ['mail', 'addressbook', 'utils', 'login', 'logout'];
    private const SETTINGS = ['', 'preferences', 'edit-prefs', 'save-prefs', 'folders', 'edit-folder',
        'save-folder', 'rename-folder', 'delete-folder', 'folder-size', 'subscribe', 'unsubscribe', 'purge'];
    private const NEVER = '/ident\w*_?switch|twofactor|password|managesieve|enigma/i';

    private $rc;
    private $device = '';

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
        return $this->rc->config->get('pwa_app_device_login') === true && $this->key() !== null;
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
            } elseif ($task === 'logout') {
                $this->forget();
            } elseif (!$this->rc->storage_connect()) {
                // the device is gone (or the mail server is down): show nothing
                if ($this->rc->storage->get_error_code() === rcube_imap_generic::ERROR_NO) {
                    $this->forget();
                }
                $this->rc->kill_session();
                $this->rc->output->redirect(['_task' => 'login', '_pwa_failed' => 1]);
            } elseif (!$this->allowed($task, $action)) {
                $this->deny($action);
            }

            return $args;
        }

        if (!empty($_SESSION['user_id']) || !$this->enabled()) {
            return $args;
        }

        if ($task === 'login' && $action === 'login') {
            $name = $this->device_name(rcube_utils::get_input_string('_user', rcube_utils::INPUT_POST));
            if ($name === '' || empty($_SESSION['temp']) || !$this->rc->check_request()) {
                return $args; // an ordinary sign-in: Roundcube's own job
            }
            $pass = rcube_utils::get_input_string('_pass', rcube_utils::INPUT_POST, true,
                $this->rc->config->get('password_charset', 'UTF-8'));
            $this->sign_in($name, $pass, !empty($_POST['_pwa_keep']));
        } elseif (($_SERVER['REQUEST_METHOD'] ?? '') === 'GET' && !isset($_GET['_remote']) && !isset($_GET['_framed'])
            && isset($_COOKIE[self::COOKIE]) && $task !== 'logout' && !isset($_GET['_pwa_failed'])
        ) {
            $saved = $this->read_cookie();
            if ($saved === null) {
                $this->forget();
            } else {
                $this->sign_in($saved['d'], $saved['p'], true);
            }
        }

        return $args;
    }

    /** IMAP as the device, from the address kept for device sessions */
    public function storage_connect($args)
    {
        $device = $this->current();

        if ($device === '') {
            return $args;
        }

        $args['user'] = $device;
        // to the same address it comes from: the server counts that as a local,
        // protected connection, as it does for 127.0.0.1
        $args['socket_options'] = $this->from_address(
            $args['socket_options'] ?? $this->rc->config->get('imap_conn_options'), (string) $args['host']);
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
        $args['smtp_conn_options'] = $this->from_address($args['smtp_conn_options'], $host);
        $args['smtp_host'] = preg_replace('/\blocalhost\b|\b127\.0\.0\.1\b/', $this->address(), $host);
        $args['smtp_user'] = $device;
        $args['smtp_pass'] = $this->rc->decrypt($_SESSION['password']);
        $args['smtp_auth_cid'] = null;
        $args['smtp_auth_pw'] = null;

        return $args;
    }

    // $host is the one configured: TLS options kept per host are found by it
    private function from_address($options, $host)
    {
        $options = (array) $options;
        rcube_utils::parse_socket_options($options, $host);
        $options = (array) $options;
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

    private function sign_in($device, $pass, $keep)
    {
        $host = $this->rc->autoselect_host();
        $mailbox = $this->mailbox($device, $host);

        $this->rc->kill_session();
        $this->device = $device;

        if ($mailbox === null || $pass === '' || !$this->rc->login($mailbox, $pass, $host)) {
            $this->device = '';
            // the same line in the log as any failed sign-in, for Fail2Ban
            $error = $this->rc->login_error();
            $this->rc->log_login($device, true, $error);
            $this->rc->plugins->exec_hook('login_failed', ['code' => $error, 'host' => $host, 'user' => $device]);
            // a mail server that is down is no reason to forget the device
            if ($mailbox === null || $error !== rcmail::ERROR_STORAGE) {
                $this->forget();
            }
            $this->go('./?_task=login&_pwa_failed=1');
        }

        $_SESSION['pwa_app_device'] = $device;
        // what the second-factor plugins look for: a device password is its own factor
        $_SESSION['twofactor_gauthenticator_login'] = time() - 1;
        $_SESSION['twofactor_gauthenticator_2FA_login'] = time();

        $this->rc->session->remove('temp');
        $this->rc->session->regenerate_id(false);
        $this->rc->session->set_auth_cookie();
        $this->rc->log_login($device);

        if ($keep) {
            $this->remember($device, $pass);
        }

        $this->go('./?_task=mail');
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

    private function deny($action)
    {
        if (isset($_REQUEST['_remote'])) {
            // identity_switch looks for new mail in the other accounts every while:
            // an empty answer, or the screen would fill with errors
            if (str_ends_with($action, 'identity_switch_newmail')) {
                header('Content-Type: application/json');
                echo json_encode(['action' => $action, 'exec' => '']);
                exit;
            }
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

    private function cookie($value, $expires)
    {
        setcookie(self::COOKIE, $value, [
            'expires' => $expires,
            'path' => (string) ($this->rc->config->get('session_path') ?: ini_get('session.cookie_path') ?: '/'),
            'secure' => rcube_utils::https_check(),
            'httponly' => true,
            'samesite' => 'Strict',
        ]);
    }

    private function remember($device, $pass)
    {
        $until = time() + 86400 * max(1, (int) $this->rc->config->get('pwa_app_device_days', 30));
        $iv = random_bytes(12);
        $data = openssl_encrypt(json_encode(['d' => $device, 'p' => $pass, 'u' => $until]),
            self::CIPHER, $this->key(), OPENSSL_RAW_DATA, $iv, $tag, self::COOKIE);

        if ($data !== false) {
            $this->cookie(base64_encode($iv . $tag . $data), $until);
        }
    }

    private function read_cookie()
    {
        $raw = is_string($_COOKIE[self::COOKIE]) ? base64_decode($_COOKIE[self::COOKIE], true) : false;

        if ($raw === false || strlen($raw) < 29) {
            return null;
        }

        $json = openssl_decrypt(substr($raw, 28), self::CIPHER, $this->key(), OPENSSL_RAW_DATA,
            substr($raw, 0, 12), substr($raw, 12, 16), self::COOKIE);
        $saved = $json === false ? null : json_decode($json, true);

        return is_array($saved) && ($saved['u'] ?? 0) > time() && !empty($saved['d']) && !empty($saved['p'])
            && $this->device_name($saved['d']) === $saved['d'] ? $saved : null;
    }

    private function forget()
    {
        if (isset($_COOKIE[self::COOKIE])) {
            $this->cookie('', 1);
            unset($_COOKIE[self::COOKIE]);
        }
    }
}
