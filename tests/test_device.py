#!/usr/bin/env python3
"""Signing in with a device password, end to end, in the lab of lab.sh.

    test_device.py [URL]      (needs Playwright; run it on the lab machine)
"""
import base64
import hashlib
import hmac
import re
import struct
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8088').rstrip('/') + '/'
LAB = '/tmp/pwa-lab'
USER, DEVICE = 'anna@example.test', 'anna_app-mobil@example.test'
PASSWORD = 'Taula-Riu47-Cotxe!Lemon-Pont82'
SECRET = 'JBSWY3DPEHPK3PXP'
STANDALONE = """(() => { const m = window.matchMedia.bind(window);
  window.matchMedia = q => q === '(display-mode: standalone)' ? {matches: true, addEventListener() {}} : m(q); })()"""
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print(('OK   ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'), flush=True)


def second_factor(on):
    value = ('["twofactor_gauthenticator"=>["activate"=>true,"secret"=>"%s","recovery_codes"=>[]]]' % SECRET) if on else '[]'
    subprocess.run(['php', '-r', f'$d=new PDO("sqlite:{LAB}/db.sqlite"); $d->prepare("UPDATE users SET preferences=?")'
                    f'->execute([serialize({value})]);'], check=True)


def totp():
    h = hmac.new(base64.b32decode(SECRET), struct.pack('>Q', int(time.time()) // 30), hashlib.sha1).digest()
    o = h[-1] & 15
    return '%06d' % ((struct.unpack('>I', h[o:o + 4])[0] & 0x7fffffff) % 1000000)


def devices(present):
    line = (f'{DEVICE}:{{PLAIN}}{PASSWORD}::::::user={USER} '
            'allow_nets=127.0.0.2/32,0.0.0.0/2,64.0.0.0/3,96.0.0.0/4,128.0.0.0/1\n')
    with open(f'{LAB}/aparells', 'w') as f:
        f.write(line if present else '')


def sign_in(page, user, password):
    page.goto(URL + '?_task=login')
    page.fill('#rcmloginuser', user)
    page.fill('#rcmloginpwd', password)
    page.click('#rcmloginsubmit')
    page.wait_for_timeout(2500)


def inside(page):
    return page.locator('#messagelist tbody tr').count() > 0


def at_login(page):
    return page.locator('#rcmloginuser').count() > 0


def cookie(ctx, name='pwa_app_device'):
    return next((c for c in ctx.cookies() if c['name'] == name), None)


def forget_session(ctx):
    """What happens after some minutes away: only the app's own cookie is left."""
    keep = [c for c in ctx.cookies() if c['name'] == 'pwa_app_device']
    ctx.clear_cookies()
    ctx.add_cookies(keep)


def run():
    devices(True)
    second_factor(False)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chromium')
        phone = p.devices['Pixel 7']

        ctx = browser.new_context(**phone)
        page = ctx.new_page()
        sign_in(page, USER, 'prova')  # the account exists in the webmail
        second_factor(True)

        ctx = browser.new_context(**phone)
        page = ctx.new_page()
        sign_in(page, USER, 'prova')
        check('the mailbox password still asks for the phone code', page.locator('[id="2FA_code"]').count() == 1)

        ctx = browser.new_context(**phone)
        ctx.add_init_script(STANDALONE)
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        sign_in(page, DEVICE, 'wrong-password')
        check('a wrong device password does not get in', at_login(page) and cookie(ctx) is None, page.url)
        sign_in(page, DEVICE, PASSWORD)
        check('the device password gets in, without the code', inside(page) and page.locator('[id="2FA_code"]').count() == 0, page.url)
        page.screenshot(path=f'/tmp/shots/7-device.png')
        kept = cookie(ctx)
        check('the app gets its cookie: hidden from scripts, this site only',
              bool(kept) and kept['httpOnly'] and kept['sameSite'] == 'Strict' and PASSWORD not in kept['value'], kept)

        forget_session(ctx)
        page.goto(URL)
        page.wait_for_timeout(2500)
        check('later, the app opens straight into the mail', inside(page), page.url)

        page.goto(URL + '?_task=mail&_action=compose')
        page.wait_for_selector('#compose-subject')
        page.fill('#_to', 'pere@example.test')
        page.fill('#compose-subject', 'Des del mobil')
        page.fill('#composebody', 'Hola')
        open(f'{LAB}/smtp.log', 'w').close()
        page.locator('.footer a.send').first.click()
        page.wait_for_timeout(3000)
        with open(f'{LAB}/smtp.log') as f:
            log = f.read()
        check('sending signs in as the device, from its own address',
              f'from=127.0.0.2 auth={DEVICE}' in log and 'Des del mobil' in log, log)

        for what, address in (('the second-factor settings', '?_task=settings&_action=plugin.twofactor_gauthenticator'),
                              ('the passwords', '?_task=settings&_action=plugin.password'),
                              ('the filters', '?_task=settings&_action=plugin.managesieve'),
                              ('the identities', '?_task=settings&_action=identities'),
                              ('another account', '?_task=mail&_action=plugin.identity_switch_do_switch')):
            page.goto(URL + address)
            page.wait_for_timeout(1200)
            check(f'closed to a device: {what}',
                  bool(re.search(r'pwa_denied|_task=mail(&_mbox=\w+)?$', page.url)), page.url)
        r = ctx.request.get(URL + '?_task=settings&_action=plugin.twofactor_gauthenticator')
        check('the code secret never reaches a device', SECRET not in r.text())
        r = ctx.request.post(URL + '?_task=settings&_action=plugin.twofactor_gauthenticator-save&_remote=1')
        check('nor can a device change it', r.status == 403, r.status)

        # --- the device is removed on the server
        devices(False)
        time.sleep(2)  # the server looks at its list of devices once a second
        page.goto(URL + '?_task=addressbook')
        page.wait_for_timeout(2500)
        check('once the device is removed, the app is out at once, contacts included',
              at_login(page) and cookie(ctx) is None, (page.url, cookie(ctx)))
        devices(True)

        # --- leaving
        sign_in(page, DEVICE, PASSWORD)
        page.goto(URL + '?_task=mail')
        page.wait_for_selector('#messagelist tbody tr')
        page.evaluate("rcmail.command('switch-task', 'logout')")
        page.wait_for_timeout(2500)
        page.goto(URL)
        page.wait_for_timeout(1500)
        check('signing out forgets the device', at_login(page) and cookie(ctx) is None, page.url)

        # --- a forged or damaged cookie
        ctx.clear_cookies()
        ctx.add_cookies([{'name': 'pwa_app_device', 'value': base64.b64encode(b'x' * 64).decode(), 'url': URL}])
        page.goto(URL)
        page.wait_for_timeout(1500)
        check('a made-up cookie gets nothing', at_login(page) and cookie(ctx) is None, page.url)

        # --- in an ordinary browser nothing is kept
        ctx2 = browser.new_context(**phone)
        page2 = ctx2.new_page()
        sign_in(page2, DEVICE, PASSWORD)
        check('outside the installed app nothing is remembered', inside(page2) and cookie(ctx2) is None, page2.url)
        check('no JavaScript errors', not errors, errors)
        browser.close()
    second_factor(False)


run()
print(f'\n{sum(results)} right, {len(results) - sum(results)} wrong')
sys.exit(0 if all(results) else 1)
