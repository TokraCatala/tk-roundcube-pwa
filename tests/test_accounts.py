#!/usr/bin/env python3
"""Several mailboxes in the app, end to end, in the lab of lab.sh.

    test_accounts.py [URL [FOLDER_OF_THE_LAB_ROUNDCUBE]]      (needs Playwright; run it on the lab machine)
"""
import base64
import json
import subprocess
import sys
import time
from urllib.parse import unquote

from playwright.sync_api import sync_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8088').rstrip('/') + '/'
LAB = '/tmp/pwa-lab'
ROUNDCUBE = sys.argv[2] if len(sys.argv) > 2 else '/tmp/lab/web'
# name: (mailbox, device, device password)
BOXES = {
    'anna': ('anna@example.test', 'anna_app-mobil@example.test', 'Taula-Riu47-Cotxe!Lemon-Pont82'),
    'biel': ('biel@example.test', 'biel_app@example.test', 'Finestra-Mar19-Bosc!Poma-Llum53'),
}
STANDALONE = """(() => { const m = window.matchMedia.bind(window);
  window.matchMedia = q => q === '(display-mode: standalone)' ? {matches: true, addEventListener() {}} : m(q); })()"""
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print(('OK   ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'), flush=True)


def devices(*names, password=None):
    lines = ''
    for name in names:
        box, device, pw = BOXES[name]
        lines += (f'{device}:{{PLAIN}}{password or pw}::::::user={box} '
                  'allow_nets=127.0.0.2/32,0.0.0.0/2,64.0.0.0/3,96.0.0.0/4,128.0.0.0/1\n')
    with open(f'{LAB}/aparells', 'w') as f:
        f.write(lines)
    time.sleep(1.5)  # the mail server looks at its list once a second


def mail(box, subject):
    d = f'{LAB}/mail/{box}'
    subprocess.run(['install', '-d', '-o', 'vmail', '-g', 'vmail', d, f'{d}/new', f'{d}/cur', f'{d}/tmp'], check=True)
    with open(f'{d}/new/{subject}.lab', 'w') as f:
        f.write(f'From: Pere <pere@example.test>\nTo: {box}\nSubject: {subject}\n'
                f'Date: Tue, 29 Dec 2026 10:00:00 +0100\nMessage-ID: <{subject}@example.test>\n\nHola.\n')
    subprocess.run(['chown', 'vmail:vmail', f'{d}/new/{subject}.lab'], check=True)


def sign_in(page, user, password, url=URL + '?_task=login'):
    if url:
        page.goto(url)
    page.fill('#rcmloginuser', user)
    page.fill('#rcmloginpwd', password)
    page.click('#rcmloginsubmit')
    page.wait_for_timeout(2500)


def device_sign_in(page, name, url=URL + '?_task=login', password=None):
    box, device, pw = BOXES[name]
    sign_in(page, device, password or pw, url)


def in_cookie(data=None, value=None):
    """Reads the app's cookie with the key of the server, or makes one from data."""
    code = """require $argv[1]; $key = base64_decode($config['pwa_app_key']);
        if ($argv[2] === 'make') { $iv = random_bytes(12);
            $d = openssl_encrypt($argv[3], 'aes-256-gcm', $key, OPENSSL_RAW_DATA, $iv, $tag, 'pwa_app_device');
            echo base64_encode($iv . $tag . $d); }
        else { $raw = base64_decode($argv[3]); echo openssl_decrypt(substr($raw, 28), 'aes-256-gcm', $key,
            OPENSSL_RAW_DATA, substr($raw, 0, 12), substr($raw, 12, 16), 'pwa_app_device'); }"""
    arg = ('make', json.dumps(data)) if data is not None else ('read', value)
    r = subprocess.run(['php', '-r', code, f'{ROUNDCUBE}/plugins/pwa_app/config.inc.php', *arg],
                       capture_output=True, text=True, check=True)
    return r.stdout if data is not None else json.loads(r.stdout)


def whose(page):
    """Which mailbox is on screen: by the mail in its list."""
    text = page.locator('#messagelist tbody').inner_text() if page.locator('#messagelist tbody tr').count() else ''
    found = [n for n in BOXES if f'CORREU-DE-{n.upper()}' in text]
    return found[0] if len(found) == 1 else None


def at_login(page):
    return page.locator('#rcmloginuser').count() > 0


def cookie(ctx, name='pwa_app_device'):
    return next((c for c in ctx.cookies() if c['name'] == name), None)


def forget_session(ctx):
    keep = [c for c in ctx.cookies() if c['name'] == 'pwa_app_device']
    ctx.clear_cookies()
    ctx.add_cookies(keep)


def options(page):
    return page.evaluate("[...document.querySelectorAll('select.pwa-app-accounts option')].map(o => o.value)")


def choose(page, value):
    """Picks an entry of the list and waits for the page it leads to (a mail server
    takes a few seconds to say no to a password)."""
    pick = "v => { const s = document.querySelector('select.pwa-app-accounts'); s.value = v; $(s).trigger('change'); }"
    if value == '-':  # asks first: no new page yet
        page.evaluate(pick, value)
        page.wait_for_timeout(1000)
        return
    with page.expect_navigation(timeout=30000):
        page.evaluate(pick, value)
    page.wait_for_timeout(2000)


def confirm(page):
    with page.expect_navigation(timeout=30000):
        page.locator('.ui-dialog-buttonpane button.mainaction').first.click()
    page.wait_for_timeout(2000)


def run():
    anna, biel = BOXES['anna'][1], BOXES['biel'][1]
    for name, (box, _, _) in BOXES.items():
        mail(box, f'CORREU-DE-{name.upper()}')
    devices('anna', 'biel')
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chromium')
        phone = p.devices['Pixel 7']

        # both mailboxes have used the webmail
        for name, (box, _, _) in BOXES.items():
            ctx = browser.new_context(**phone)
            sign_in(ctx.new_page(), box, 'prova')
            ctx.close()

        ctx = browser.new_context(**phone)
        ctx.add_init_script(STANDALONE)
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        device_sign_in(page, 'anna')
        check('the first mailbox gets in', whose(page) == 'anna', page.url)
        check('one mailbox: the list offers only to add another', options(page) == [anna, '+'], options(page))

        # --- adding the second one
        choose(page, '+')
        check('"add" leads to the sign-in page', at_login(page) and '_pwa_add=1' in page.url, page.url)
        check('which says what to type, and has a way back',
              page.locator('.pwa-app-note a').count() == 1 and page.locator('input[name=_pwa_add]').count() == 1)
        page.screenshot(path='/tmp/shots/8-add.png')
        page.reload()
        page.wait_for_timeout(1500)
        check('reloading stays there, without signing in by itself', at_login(page), page.url)

        page.locator('.pwa-app-note a').click()
        page.wait_for_timeout(2500)
        check('the way back returns to the first one', whose(page) == 'anna', page.url)

        choose(page, '+')
        sign_in(page, BOXES['biel'][0], 'prova', None)
        check('the ordinary address is not taken there', at_login(page) and '_pwa_add=name' in page.url, page.url)
        device_sign_in(page, 'biel', None, password='wrong-password')
        check('a wrong password keeps both the page and the first mailbox',
              at_login(page) and '_pwa_add=1' in page.url and cookie(ctx) is not None, page.url)
        device_sign_in(page, 'biel', None)
        check('the second mailbox gets in', whose(page) == 'biel', page.url)
        check('both are in the list, this one chosen', options(page) == [anna, biel, '+', '-']
              and page.locator('select.pwa-app-accounts').input_value() == biel, options(page))
        value = unquote(cookie(ctx)['value'])
        check('the cookie holds no readable password',
              all(pw not in value and pw.encode() not in base64.b64decode(value) for _, _, pw in BOXES.values()))
        page.screenshot(path='/tmp/shots/9-two.png')

        data = in_cookie(value=unquote(cookie(ctx)['value']))
        check('the current one is also kept as up to 0.2, so going back a version keeps the app in',
              data['d'] == biel and data['p'] == BOXES['biel'][2], data.get('d'))

        # --- a sign-in kept by 0.2 is carried over
        old = browser.new_context(**phone)
        old.add_init_script(STANDALONE)
        old.add_cookies([{'name': 'pwa_app_device', 'url': URL, 'value': in_cookie(
            {'d': anna, 'p': BOXES['anna'][2], 'u': int(time.time()) + 3600}).replace('+', '%2B').replace('/', '%2F').replace('=', '%3D')}])
        older = old.new_page()
        older.goto(URL)
        older.wait_for_timeout(2500)
        check('a sign-in kept by 0.2 still opens the app', whose(older) == 'anna' and options(older) == [anna, '+'],
              (older.url, options(older)))
        old.close()

        # --- going from one to the other
        choose(page, anna)
        check('changing to the first', whose(page) == 'anna' and '_pwa_account' not in page.url, page.url)
        choose(page, biel)
        check('and to the second', whose(page) == 'biel', page.url)
        forget_session(ctx)
        page.goto(URL)
        page.wait_for_timeout(2500)
        check('later the app opens in the last one used', whose(page) == 'biel', page.url)

        page.goto(URL + '?_task=mail&_action=compose')
        page.wait_for_selector('#compose-subject')
        page.fill('#_to', 'pere@example.test')
        page.fill('#compose-subject', 'Des de biel')
        page.fill('#composebody', 'Hola')
        open(f'{LAB}/smtp.log', 'w').close()
        page.locator('.footer a.send').first.click()
        page.wait_for_timeout(3000)
        with open(f'{LAB}/smtp.log') as f:
            log = f.read()
        check('after changing, mail goes out as that mailbox', f'from=127.0.0.2 auth={biel}' in log, log)
        page.goto(URL + '?_task=mail')
        page.wait_for_timeout(2500)

        # --- the folders panel on the phone: the list is there, and works with a tap
        page.locator('#layout-list a.back-sidebar-button').first.click()
        page.wait_for_timeout(800)
        check('the list is visible in the folders panel', page.locator('select.pwa-app-accounts').is_visible())
        page.screenshot(path='/tmp/shots/10-folders.png')
        with page.expect_navigation(timeout=30000):
            page.locator('select.pwa-app-accounts').select_option(anna)
        page.wait_for_timeout(2000)
        check('choosing there changes the mailbox', whose(page) == 'anna', page.url)

        # --- a change nobody asked for
        r = ctx.request.post(URL + '?_task=mail&_action=plugin.pwa_app_account',
                             form={'_do': 'switch', '_account': biel, '_token': 'made-up'}, max_redirects=0)
        page.goto(URL + '?_task=mail')
        page.wait_for_timeout(2000)
        check('a change without the token of the session does nothing', whose(page) == 'anna', (r.status, page.url))
        r = ctx.request.get(URL + '?_task=mail&_action=plugin.pwa_app_account&_do=switch&_account=' + biel,
                            max_redirects=0)
        page.goto(URL + '?_task=mail')
        page.wait_for_timeout(2000)
        check('nor does a link', whose(page) == 'anna', (r.status, page.url))

        # --- a device removed on the server: only that mailbox goes
        devices('anna')
        page.goto(URL + '?_task=mail')
        page.wait_for_timeout(2000)
        choose(page, biel)
        check('a removed device does not get in', at_login(page) and '_pwa_failed' in page.url, page.url)
        check('the way back is offered', page.locator('.pwa-app-note a').count() == 1)
        page.locator('.pwa-app-note a').click()
        page.wait_for_timeout(2500)
        check('the other mailbox is still there, and the removed one is not',
              whose(page) == 'anna' and options(page) == [anna, '+'], (page.url, options(page)))

        # ... and if it is the one in use
        devices('anna', 'biel')
        choose(page, '+')
        device_sign_in(page, 'biel', None)
        check('added again', whose(page) == 'biel' and len(options(page)) == 4, options(page))
        devices('anna')
        page.goto(URL + '?_task=addressbook')
        page.wait_for_timeout(2500)
        check('removed while in use: out at once', at_login(page), page.url)
        page.goto(URL)
        page.wait_for_timeout(2500)
        check('and the app goes on with the other one', whose(page) == 'anna' and options(page) == [anna, '+'],
              (page.url, options(page)))

        # --- taking one out from the app
        devices('anna', 'biel')
        choose(page, '+')
        device_sign_in(page, 'biel', None)
        choose(page, '-')
        page.screenshot(path='/tmp/shots/11-remove.png')
        page.locator('.ui-dialog-buttonpane button.cancel').first.click()
        page.wait_for_timeout(800)
        check('"remove" asks first, and cancelling changes nothing',
              whose(page) == 'biel' and page.locator('select.pwa-app-accounts').input_value() == biel)
        choose(page, '-')
        confirm(page)
        check('once confirmed, that mailbox is out and the other is on screen',
              whose(page) == 'anna' and options(page) == [anna, '+'], (page.url, options(page)))

        # --- leaving forgets every mailbox
        choose(page, '+')
        device_sign_in(page, 'biel', None)
        page.evaluate("rcmail.command('switch-task', 'logout')")
        page.wait_for_timeout(2500)
        page.goto(URL)
        page.wait_for_timeout(1500)
        check('signing out forgets all of them', at_login(page) and cookie(ctx) is None
              and page.locator('.pwa-app-note a').count() == 0, page.url)

        # --- an ordinary browser keeps nothing and has no list
        ctx2 = browser.new_context(**phone)
        page2 = ctx2.new_page()
        device_sign_in(page2, 'anna')
        check('outside the installed app: no list', whose(page2) == 'anna' and cookie(ctx2) is None
              and page2.locator('select.pwa-app-accounts').count() == 0)

        # --- and the ordinary webmail neither
        ctx3 = browser.new_context(**phone)
        ctx3.add_init_script(STANDALONE)
        page3 = ctx3.new_page()
        sign_in(page3, BOXES['anna'][0], 'prova')
        check('the ordinary webmail has no list', whose(page3) == 'anna'
              and page3.locator('select.pwa-app-accounts').count() == 0)
        check('no JavaScript errors', not errors, errors)
        browser.close()
    devices('anna')


run()
print(f'\n{sum(results)} right, {len(results) - sum(results)} wrong')
sys.exit(0 if all(results) else 1)
