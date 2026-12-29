#!/usr/bin/env python3
"""What the independent review found, as tests. Run on the lab machine of lab.sh, as root.

    test_review.py FOLDER_OF_THE_LAB_ROUNDCUBE [--guard]

It removes and installs the plugin again while it runs. --guard: the webmail also has
a plugin "tokra_codi" first in its list (a second-factor guard of the server).
"""
import base64
import os
import re
import subprocess
import sys
import time

import requests

HERE = os.path.dirname(os.path.realpath(__file__))
RC = os.path.realpath(sys.argv[1])
URL = 'http://localhost:8088/'
LAB = '/tmp/pwa-lab'
USER, DEVICE = 'anna@example.test', 'anna_app-mobil@example.test'
PASSWORD = 'Taula-Riu47-Cotxe!Lemon-Pont82'
SECRET = 'JBSWY3DPEHPK3PXP'
NETS = '127.0.0.2/32,0.0.0.0/2,64.0.0.0/3,96.0.0.0/4,128.0.0.0/1'
results = []
GUARD = '--guard' in sys.argv


def check(name, ok, detail=''):
    results.append(ok)
    print(('OK   ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'), flush=True)


def php(code):
    return subprocess.run(['php', '-r', f'$d=new PDO("sqlite:{LAB}/db.sqlite"); {code}'],
                          check=True, capture_output=True, text=True).stdout


def second_factor(on):
    value = ('["twofactor_gauthenticator"=>["activate"=>true,"secret"=>"%s","recovery_codes"=>[]]]' % SECRET) if on else '[]'
    php(f'$d->prepare("UPDATE users SET preferences=?")->execute([serialize({value})]);')


def unlock():
    php('$d->exec("UPDATE users SET failed_login=NULL, failed_login_counter=NULL");')


def devices():
    with open(f'{LAB}/aparells', 'w') as f:
        f.write(f'{DEVICE}:{{PLAIN}}{PASSWORD}::::::user={USER} allow_nets={NETS}\n')


def install(*args):
    r = subprocess.run([f'{HERE}/../install.sh', '--path', RC, '--web', 'rcweb', *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    conf = f'{RC}/plugins/pwa_app/config.inc.php'
    if not args and os.path.exists(conf):
        with open(conf) as f:
            text = f.read()
        if "$config['pwa_app_device_login'] = true;" not in text:
            with open(conf, 'a') as f:
                f.write("$config['pwa_app_device_login'] = true;\n")
    time.sleep(2.5)  # PHP looks at changed files every two seconds


CONF = f'{RC}/config/config.inc.php'
STAND_IN = r'''<?php
// Only for the tests: what identity_switch does with the password of a session.
// It keeps it as the mailbox's own, and from then on signs in with the one it kept.
class identity_switch extends rcube_plugin
{
    public $task = '?(?!login).*';

    public function init()
    {
        $rc = rcmail::get_instance();
        if (empty($_SESSION['password'])) {
            return;
        }
        $kept = $rc->config->get('stand_in_password');
        if (!$kept) {
            $kept = $_SESSION['password'];
            $rc->user->save_prefs(['stand_in_password' => $kept]);
        }
        $this->add_hook('storage_connect', function ($args) use ($rc, $kept) {
            $args['pass'] = $rc->decrypt($kept);
            return $args;
        });
    }
}
'''


def add_to_config(line):
    with open(CONF, 'a') as f:
        f.write(f'{line} // of-the-test\n')
    time.sleep(2.5)


def clean_config():
    with open(CONF) as f:
        lines = [x for x in f if '// of-the-test' not in x]
    with open(CONF, 'w') as f:
        f.writelines(lines)
    time.sleep(2.5)


def stored():
    return php('echo preg_match(\'/stand_in_password";s:\\d+:"([^"]+)"/\', '
               '(string) $d->query("SELECT preferences FROM users")->fetchColumn(), $m) ? $m[1] : "";')


def background(s):
    """What every page asks for on its own, from the page of the settings."""
    page = s.get(URL + '?_task=mail').text
    head = {'X-Roundcube-Request': re.search(r'"request_token":"([^"]+)"', page).group(1)}
    url = URL + '?_task=settings&_remote=1&_action='
    return {
        'refresh': s.post(url + 'refresh', data={'_last': '0'}, headers=head).status_code,
        'keep-alive': s.get(url + 'keep-alive', headers=head).status_code,
        'save-pref': s.post(url + 'save-pref', data={'_name': 'collapsed_folders', '_value': ''}, headers=head).status_code,
        'response-get': s.get(url + 'response-get&_id=none', headers=head).status_code,
    }


def token(html):
    return re.search(r'name="_token" value="([^"]+)"', html).group(1)


def sign_in(user, password, keep=True):
    s = requests.Session()
    s.trust_env = False
    page = s.get(URL + '?_task=login').text
    data = {'_token': token(page), '_task': 'login', '_action': 'login', '_timezone': 'Europe/Madrid',
            '_url': '', '_user': user, '_pass': password}
    if keep:
        data['_pwa_keep'] = '1'
    start = time.time()
    r = s.post(URL + '?_task=login', data=data, allow_redirects=False)
    took = time.time() - start
    return s, r, took


def kept(s):
    return s.cookies.get('pwa_app_device')


def only_cookie(s):
    """What is left some minutes later: the app's own cookie."""
    n = requests.Session()
    n.trust_env = False
    n.cookies.set('pwa_app_device', kept(s), domain='localhost.local', path='/')
    return n


def inside(r):
    return 'id="messagelist"' in r.text


def secret_from(s, login_task=True):
    found = []
    for q in ('?_task=settings&_action=plugin.twofactor_gauthenticator',
              '?_task=settings&_action=twofactor_gauthenticator',
              '?_task=login&_action=plugin.twofactor_gauthenticator',
              '?_task=login&_action=twofactor_gauthenticator',
              '?_task=mail&_action=plugin.twofactor_gauthenticator'):
        if not login_task and '_task=login' in q:
            continue
        for headers in ({}, {'X-Roundcube-Request': 'x'}):
            if SECRET in s.get(URL + q, headers=headers).text:
                found.append(q)
    return found


def renamed(s):
    """Somebody who holds the cookies of a device session and calls them as Roundcube's own."""
    n = requests.Session()
    n.trust_env = False
    jar = {c.name: c.value for c in s.cookies}
    for name, value in jar.items():
        n.cookies.set(name, value, domain='localhost.local', path='/')
    for name, value in jar.items():
        if name.startswith('pwa_app'):
            n.cookies.set('roundcube_sessauth', value, domain='localhost.local', path='/')
    return n


def run():
    devices()
    second_factor(False)
    unlock()
    s, r, _ = sign_in(USER, 'prova', keep=False)  # the account exists in the webmail
    assert r.status_code == 302, r.text[:400]
    second_factor(True)

    s, r, _ = sign_in(DEVICE, PASSWORD)
    check('the device gets in', r.status_code == 303 and inside(s.get(URL + '?_task=mail')), r.status_code)
    check('a device never reads the code secret', not secret_from(s), secret_from(s))

    # 1. the plugin goes away while a device session is open
    def two():
        sessions = []
        for _ in range(2):
            s, _r, _t = sign_in(DEVICE, PASSWORD)
            s.get(URL + '?_task=mail')
            sessions.append(s)
        return (('as it is', sessions[0]), ('with the cookie renamed', renamed(sessions[1])))

    open_sessions = two()
    install('--remove')
    try:
        for what, who in open_sessions:
            found = secret_from(who)
            check(f'1. plugin removed, {what}: no code secret', not found, found)
            check(f'1. plugin removed, {what}: no mail', not inside(who.get(URL + '?_task=mail')))
    finally:
        install()

    # ... or only leaves the list of plugins, without the installer
    open_sessions = two()
    conf = f'{RC}/config/config.inc.php'
    with open(conf) as f:
        before = f.read()
    try:
        with open(conf, 'w') as f:
            f.write(re.sub(r"(?s)// >>> tk-roundcube-pwa.*?// <<< tk-roundcube-pwa\n", '', before))
        time.sleep(2.5)
        for what, who in open_sessions:
            # Roundcube does not check its session cookie on the "login" task: only
            # a guard such as tokra_codi closes that one when the plugin is not there
            found = secret_from(who, login_task=GUARD)
            check(f'1. plugin taken out by hand, {what}: no code secret', not found, found)
            r = who.get(URL + '?_task=mail')
            check(f'1. plugin taken out by hand, {what}: no mail', not inside(r),
                  (r.status_code, r.url, re.findall(r'<body[^>]*class="([^"]*)"', r.text)[:1], 'rcmloginuser' in r.text))
    finally:
        with open(conf, 'w') as f:
            f.write(before)
        time.sleep(2.5)

    # 2. signing out once the session has expired
    s, r, _ = sign_in(DEVICE, PASSWORD)
    old = only_cookie(s)
    r = old.get(URL + '?_task=logout&_token=whatever')
    again = old.get(URL)
    check('2. signing out with an expired session does not sign in again', not inside(r) and not inside(again))
    check('2. ... and forgets the device', not kept(old), 'the cookie is still there')

    # 3. somebody else's wrong passwords
    s, r, _ = sign_in(DEVICE, PASSWORD)
    victim = only_cookie(s)
    for _ in range(4):
        sign_in('anna_app-intrus@example.test', 'wrong')
    r = victim.get(URL, allow_redirects=False)
    check("3. someone's wrong passwords do not erase my saved sign-in", bool(kept(victim)), r.status_code)
    unlock()
    r = victim.get(URL)
    check('3. ... and it works once the lock is over', inside(r), r.url)
    # a password that the mail server refuses still is forgotten
    with open(f'{LAB}/aparells', 'w') as f:
        f.write('')
    time.sleep(2)
    gone = only_cookie(victim)
    gone.get(URL, allow_redirects=False)
    check('3. a removed device is still forgotten', not kept(gone))
    devices()
    time.sleep(2)

    # 4. does the time of the answer tell which mailboxes exist?
    times = {}
    for name in ('anna_app-x@example.test', 'ningu_app-x@example.test'):
        unlock()
        times[name] = [sign_in(name, 'wrong')[2] for _ in range(3)]
    for _ in range(4):
        sign_in('anna_app-x@example.test', 'wrong')
    times['locked'] = [sign_in('anna_app-x@example.test', 'wrong')[2]]
    unlock()
    every = [t for v in times.values() for t in v]
    check('4. same time for a mailbox that exists, one that does not and a locked one', max(every) - min(every) < 0.6,
          {k: [round(t, 2) for t in v] for k, v in times.items()})

    # 6. the shortcut "new message" after the session has expired
    s, r, _ = sign_in(DEVICE, PASSWORD)
    old = only_cookie(s)
    r = old.get(URL + '?_task=mail&_action=compose')
    check('6. the "new message" shortcut ends writing a message', 'compose-subject' in r.text, r.url)
    s, r, _ = sign_in(DEVICE, PASSWORD)
    r = only_cookie(s).get(URL + '?_task=addressbook')
    check('6. the "contacts" shortcut ends in the contacts', 'task-addressbook' in r.text, r.url)
    s, r, _ = sign_in(DEVICE, PASSWORD)
    r = only_cookie(s).get(URL + '?_task=settings&_action=identities')
    check('6. no other place is opened by the address', inside(r), r.url)

    # 7. a plugin that keeps the password of a session, as identity_switch does
    stand_in = f'{RC}/plugins/identity_switch'
    if os.path.exists(stand_in):
        print('     (7 and 8 left out: this Roundcube has an identity_switch of its own)')
    else:
        os.mkdir(stand_in)
        try:
            with open(f'{stand_in}/identity_switch.php', 'w') as f:
                f.write(STAND_IN)
            os.chmod(stand_in, 0o755)
            os.chmod(f'{stand_in}/identity_switch.php', 0o644)
            add_to_config("$config['plugins'][] = 'identity_switch';")
            second_factor(True)  # writes the preferences anew
            unlock()
            s, r, _ = sign_in(USER, 'prova', keep=False)
            s.get(URL + '?_task=mail')
            kept_password = stored()
            check('7. (the stand-in has kept the password of the mailbox)', bool(kept_password), r.status_code)
            s, r, _ = sign_in(DEVICE, PASSWORD)
            r2 = s.get(URL + '?_task=mail')
            check('7. with identity_switch, the device gets in', r.status_code == 303 and inside(r2), r2.url)
            check('7. ... and what identity_switch keeps is not touched', stored() == kept_password)

            # 8. listed the wrong way round
            clean_config()
            add_to_config("$config['plugins'] = array_values(array_unique(array_merge(['identity_switch'], "
                          "$config['plugins'])));")
            r2 = s.get(URL + '?_task=mail')
            check('8. identity_switch first: open device sessions end', not inside(r2), r2.url)
            s, r, _ = sign_in(DEVICE, PASSWORD)
            check('8. ... and no device gets in', r.status_code != 303 and not inside(s.get(URL + '?_task=mail')),
                  r.status_code)
            check('8. ... and what identity_switch keeps is not touched', stored() == kept_password)
        finally:
            clean_config()
            os.remove(f'{stand_in}/identity_switch.php')
            os.rmdir(stand_in)
            unlock()

    # 9. the settings of a device session do not fill with errors
    second_factor(True)
    s, r, _ = sign_in(DEVICE, PASSWORD)
    got = background(s)
    check('9. what the pages ask for on their own is answered', set(got.values()) == {200}, got)
    r = s.get(URL + '?_task=settings&_remote=1&_action=plugin.password')
    check('9. ... and the rest is still refused', r.status_code == 403, r.status_code)

    # 10. a link from another site cannot sign the device out
    s, r, _ = sign_in(DEVICE, PASSWORD)
    sent = [c for c in r.raw.headers.getlist('Set-Cookie') if c.startswith('pwa_app_')]
    check('10. the session cookie is sent like Roundcube\'s own, and so is the saved sign-in',
          any(c.startswith('pwa_app_session=') and 'samesite=lax' in c.lower() for c in sent)
          and any(c.startswith('pwa_app_device=') and 'samesite=lax' in c.lower() for c in sent), sent)
    r = s.get(URL + '?_task=logout')
    check('10. a sign-out link without the token does not forget the device',
          bool(kept(s)) and inside(s.get(URL + '?_task=mail')), r.status_code)
    page = s.get(URL + '?_task=mail').text
    r = s.get(URL + '?_task=logout&_token=' + re.search(r'"request_token":"([^"]+)"', page).group(1))
    check('10. ... the real one does', not kept(s) and not inside(s.get(URL + '?_task=mail')), r.status_code)

    # 11. a configuration with its block broken is not touched
    with open(CONF) as f:
        whole = f.read()
    broken = whole.replace('// <<< tk-roundcube-pwa\n', '') + "$config['kept'] = 'kept';\n"
    with open(CONF, 'w') as f:
        f.write(broken)
    r = subprocess.run([f'{HERE}/../install.sh', '--path', RC, '--web', 'rcweb'], capture_output=True, text=True)
    with open(CONF) as f:
        after = f.read()
    check('11. without its closing line, the installer changes nothing', r.returncode != 0 and after == broken,
          r.stdout + r.stderr)
    with open(CONF, 'w') as f:
        f.write(whole)
    time.sleep(2.5)
    second_factor(False)


run()
print(f'\n{sum(results)} right, {len(results) - sum(results)} wrong')
sys.exit(0 if all(results) else 1)
