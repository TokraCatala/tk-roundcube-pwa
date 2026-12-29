#!/usr/bin/env python3
"""The installed app is closed and opened again from its icon, in the lab of lab.sh.

    test_reopen.py [URL]      (needs Playwright; run it on the lab machine)

Android opens an installed app as a visit that comes from another site, so a
SameSite=Strict cookie is not sent: here the app is opened from a page of no site.
"""
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8088').rstrip('/') + '/'
LAB = '/tmp/pwa-lab'
BOXES = {'anna': ('anna@example.test', 'anna_app-mobil@example.test', 'Taula-Riu47-Cotxe!Lemon-Pont82'),
         'biel': ('biel@example.test', 'biel_app@example.test', 'Finestra-Mar19-Bosc!Poma-Llum53')}
STANDALONE = """(() => { const m = window.matchMedia.bind(window);
  window.matchMedia = q => q === '(display-mode: standalone)' ? {matches: true, addEventListener() {}} : m(q); })()"""
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('OK   ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'), flush=True)


def sign_in(page, name):
    page.fill('#rcmloginuser', BOXES[name][1])
    page.fill('#rcmloginpwd', BOXES[name][2])
    with page.expect_navigation(timeout=60000):
        page.click('#rcmloginsubmit')
    page.wait_for_timeout(1500)


def from_elsewhere(page, query=''):
    page.goto('about:blank')
    page.set_content(f'<a id="x" href="{URL}{query}">x</a>')
    with page.expect_navigation(timeout=60000):
        page.click('#x')
    page.wait_for_timeout(2000)


def inside(page):
    return page.locator('#messagelist').count() == 1


def current(page):
    return page.evaluate('rcmail.env.pwa_app_account')


with open(f'{LAB}/aparells', 'w') as f:
    for box, device, pw in BOXES.values():
        f.write(f'{device}:{{PLAIN}}{pw}::::::user={box} '
                'allow_nets=127.0.0.2/32,0.0.0.0/2,64.0.0.0/3,96.0.0.0/4,128.0.0.0/1\n')
time.sleep(1.5)

with sync_playwright() as p, tempfile.TemporaryDirectory() as folder:
    def app():
        ctx = p.chromium.launch_persistent_context(folder, locale='ca-ES', **{k: v for k, v in p.devices['Pixel 7'].items() if k != 'default_browser_type'})
        ctx.add_init_script(STANDALONE)
        return ctx, ctx.new_page()

    browser = p.chromium.launch()
    for box, _, _ in BOXES.values():
        page = browser.new_page()
        page.goto(URL)
        page.fill('#rcmloginuser', box)
        page.fill('#rcmloginpwd', 'prova')
        with page.expect_navigation():
            page.click('#rcmloginsubmit')
    browser.close()

    ctx, page = app()
    page.goto(URL + '?_task=login')
    sign_in(page, 'anna')
    page.evaluate("$('select.pwa-app-accounts').val('+').trigger('change')")
    page.wait_for_selector('#rcmloginuser')
    sign_in(page, 'biel')
    check('two mailboxes, biel on screen', inside(page) and current(page) == BOXES['biel'][1])
    ctx.close()

    for turn in (1, 2):
        ctx, page = app()
        from_elsewhere(page)
        check(f'closed and opened from the icon ({turn}): still in, same mailbox',
              inside(page) and current(page) == BOXES['biel'][1], page.url)
        ctx.close()

    ctx, page = app()
    from_elsewhere(page, '?_task=mail&_pwa_account=' + BOXES['anna'][1])
    check('a link from elsewhere does not choose the mailbox', inside(page) and current(page) == BOXES['biel'][1], page.url)
    ctx.clear_cookies(name='pwa_app_session')
    ctx.clear_cookies(name='roundcube_sessid')
    from_elsewhere(page, '?_task=logout')
    from_elsewhere(page)
    check('a sign-out link from elsewhere does not forget the mailboxes', inside(page), page.url)
    page.evaluate("rcmail.command('switch-task', 'logout')")
    page.wait_for_selector('#rcmloginuser')
    ctx.close()
    ctx, page = app()
    from_elsewhere(page)
    check('a real sign-out does', not inside(page), page.url)
    ctx.close()

print(f'\n{results.count(True)} right, {results.count(False)} wrong')
sys.exit(not all(results))
