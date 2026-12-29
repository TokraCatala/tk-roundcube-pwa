#!/usr/bin/env python3
"""Tests pwa_app in the lab of lab.sh, with Chromium pretending to be a phone.

    test_pwa.py [URL] [SCREENSHOT_FOLDER]     (needs Playwright for Python)
"""
import json
import sys

from playwright.sync_api import sync_playwright

URL = (sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8088').rstrip('/') + '/'
SHOTS = sys.argv[2] if len(sys.argv) > 2 else '/tmp/pwa-lab'
# Chromium has no way to fake an installed app: the page is told that it is one
STANDALONE = """(() => { const m = window.matchMedia.bind(window);
  window.matchMedia = q => q === '(display-mode: standalone)' ? {matches: true, addEventListener() {}} : m(q); })()"""
# Android's "back" is a close request if the page watches for one, and history if not.
# The test keeps count of the watchers to send that request itself (the Escape key of a
# desktop Chromium is not the same: the webmail takes it as a keyboard shortcut)
WATCHERS = """window.__watching = new Set(); if (window.CloseWatcher) { const Real = window.CloseWatcher;
  window.CloseWatcher = class extends Real {
    constructor() { super(); window.__watching.add(this); this.addEventListener('close', () => window.__watching.delete(this)); }
    destroy() { window.__watching.delete(this); super.destroy(); } }; }"""
# as in Safari: no close watchers, the history does the work
NO_WATCHERS = "delete window.CloseWatcher;"
results = []


def check(name, ok, detail=''):
    results.append(ok)
    print(('OK   ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'))


def visible(page, panel):
    return page.evaluate(f"!document.getElementById('layout-{panel}').classList.contains('hidden')")


def login(page):
    page.goto(URL)
    page.fill('#rcmloginuser', 'anna@example.test')
    page.fill('#rcmloginpwd', 'prova')
    page.click('#rcmloginsubmit')
    page.wait_for_selector('#messagelist tbody tr')


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chromium')
        phone = p.devices['Pixel 7']

        # --- in the browser, as anybody who arrives
        ctx = browser.new_context(**phone)
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(URL)
        page.evaluate('navigator.serviceWorker.ready.then(() => 1)')
        cdp = ctx.new_cdp_session(page)
        m = cdp.send('Page.getAppManifest')
        check('the manifest has no errors', not m.get('errors'), m.get('errors'))
        data = json.loads(m.get('data') or '{}')
        check('name and standalone', data.get('name') == 'Correu de prova' and data.get('display') == 'standalone', data.get('name'))
        page.reload()
        page.wait_for_timeout(1000)
        inst = cdp.send('Page.getInstallabilityErrors').get('installabilityErrors', [])
        # a private window cannot install anything: that one does not count
        inst = [e for e in inst if e.get('errorId') != 'in-incognito']
        check('Chromium says it can be installed', not inst, inst)
        check('the service worker controls the page', page.evaluate('!!navigator.serviceWorker.controller'))
        page.screenshot(path=f'{SHOTS}/1-login.png')
        login(page)
        check('signing in works with the theme and the second-factor plugin', page.locator('#messagelist tbody tr').count() == 3)
        for f in ('icon-192.png', 'icon-512.png', 'maskable-512.png', 'apple-180.png'):
            r = ctx.request.get(f'{URL}?_task=login&_pwa=icon&_file={f}')
            check(f'icon {f}', r.status == 200 and r.body()[:4] == b'\x89PNG', r.status)
        r = ctx.request.get(f'{URL}?_task=login&_pwa=icon&_file=../config.inc.php')
        check('no other file comes out through the icon address', r.status == 404, r.status)
        page.reload()
        page.wait_for_selector('#messagelist tbody tr')
        check('asking for those files does not end the session', page.locator('#rcmloginuser').count() == 0)
        keys = page.evaluate("""caches.keys().then(ks => Promise.all(ks.map(k => caches.open(k).then(c => c.keys())
            .then(rs => rs.map(r => new URL(r.url).search))))).then(a => a.flat())""")
        check('the phone keeps only the offline page and the icon', len(keys) == 2 and all('_pwa=' in k for k in keys), keys)

        # --- the public files: no cookie, strict headers
        anon = p.request.new_context()
        for name, query in (('manifest', 'manifest'), ('worker', 'sw'), ('offline', 'offline'), ('icon', 'icon&_file=icon-192.png')):
            r = anon.get(f'{URL}?_task=login&_pwa={query}')
            h = r.headers
            csp = h.get('content-security-policy', '')
            ok = (r.status == 200 and 'set-cookie' not in h and "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
                  and h.get('x-content-type-options') == 'nosniff' and h.get('referrer-policy') == 'no-referrer'
                  and h.get('cross-origin-resource-policy') == 'same-origin')
            check(f'{name}: no cookie and strict headers', ok, h)
        check('only reading is allowed', anon.post(f'{URL}?_task=login&_pwa=manifest').status == 405)
        anon.dispose()

        # --- sharing and mailto: nothing unless they are turned on
        if 'share_target' not in data:
            check('sharing and mailto are off by default', 'protocol_handlers' not in data, list(data))
            page.goto(URL + '?_pwa_title=Assumpte&_pwa_text=Text')
            page.wait_for_timeout(1500)
            check('with sharing off, its address does nothing', '_action=compose' not in page.url, page.url)
        else:
            r = ctx.request.get(URL + '?_pwa_title=x&_pwa_text=y', headers={'Sec-Fetch-Site': 'cross-site'}, max_redirects=0)
            check('another website cannot use the share address', r.status != 303, r.status)
            page.goto(URL + '?_pwa_title=Assumpte%0D%0Acompartit&_pwa_text=Text+compartit&_pwa_url=https%3A%2F%2Fexample.org%2F')
            page.wait_for_selector('#compose-subject')
            check('shared text opens a new message',
                  page.input_value('#compose-subject') == 'Assumpte compartit' and 'Text compartit\nhttps://example.org/' in page.input_value('#composebody'),
                  (page.url, page.input_value('#compose-subject'), page.input_value('#composebody')[:80]))
            page.goto(URL + '?_task=mail&_action=compose&_to=mailto%3Apere%40example.test')
            page.wait_for_selector('#compose-subject')
            to = page.input_value('#_to')
            check('a mailto: address fills the recipient', 'pere@example.test' in to and 'mailto' not in to, to)

        # --- scheduled sending, where the server has si_send_later
        page.goto(URL + '?_task=mail&_action=compose')
        page.wait_for_selector('#compose-subject')
        page.wait_for_timeout(1500)
        if page.locator('a.si-send-later').count():
            check('on a phone "send later" is in the bottom bar', page.locator('.footer a.si-send-later:visible').count() == 1)

        # --- themes, chosen by each user in Settings
        def choose(theme):
            page.goto(URL + '?_task=settings&_action=preferences')
            page.wait_for_timeout(1000)
            page.locator('#rcmrowgeneral').click()
            frame = page.frame_locator('#preferences-frame')
            frame.locator('#rcmfd_pwa_app_theme').wait_for(state='attached')
            options = frame.locator('#rcmfd_pwa_app_theme option').evaluate_all('o => o.map(e => e.value)')
            frame.locator('#rcmfd_pwa_app_theme').select_option(theme)
            page.screenshot(path=f'{SHOTS}/8-theme-setting.png')
            page.locator('.footer a.submit:visible').first.click()
            page.wait_for_timeout(3500)
            page.goto(URL + '?_task=mail')
            page.wait_for_selector('#messagelist tbody tr')
            return options, page.evaluate('document.documentElement.className')

        options, classes = choose('base')
        check('the themes are offered in Settings', 'base' in options and 'fluent' in options, options)
        check('the chosen theme is applied', 'pwa-app-theme-base' in classes.split(), classes)
        _, classes = choose('fluent')
        check('and it can be changed back', 'pwa-app-theme-fluent' in classes.split(), classes)

        # --- what a screen reader hears, and zooming with two fingers
        unnamed = []
        for where in ('?_task=mail', '?_task=addressbook', '?_task=settings&_action=identities'):
            page.goto(URL + where)
            page.wait_for_timeout(2000)
            # a round button or an icon one: a name of its own, or nothing is read out
            unnamed += page.evaluate("""() => [...document.querySelectorAll('.header a.button, .floating-action-buttons a')]
                .filter(a => !a.getAttribute('aria-label') && !a.title && !a.innerText.trim()
                    && (a.offsetWidth || a.closest('.floating-action-buttons')))
                .map(a => a.className)""")
        check('icon buttons have a name', not unnamed, unnamed)
        viewport = page.evaluate("document.querySelector('meta[name=viewport]').content")
        check('on Android the message can be zoomed', 'maximum-scale' not in viewport and 'user-scalable' not in viewport, viewport)

        # --- leaving a new message on a phone
        page.goto(URL + '?_task=mail&_action=compose')
        page.wait_for_selector('.pwa-app-close-compose', timeout=5000)
        page.wait_for_timeout(1000)
        page.locator('.pwa-app-close-compose').click()
        page.wait_for_selector('#messagelist', timeout=8000)
        check('an empty new message closes with the cross', '_action=compose' not in page.url, page.url)
        page.goto(URL + '?_task=mail&_action=compose')
        page.wait_for_selector('#compose-subject')
        page.wait_for_timeout(1000)
        page.fill('#compose-subject', 'a mitges')
        page.locator('.pwa-app-close-compose').click()
        page.wait_for_timeout(1000)
        check('with something written it asks first', page.locator('.ui-dialog:visible').count() == 1 and '_action=compose' in page.url, page.url)
        page.screenshot(path=f'{SHOTS}/7-close.png')
        page.locator('.ui-dialog:visible button.discard, .ui-dialog:visible button.mainaction').first.click()
        page.wait_for_timeout(2000)
        check('and leaves if you say so', '_action=compose' not in page.url, page.url)

        # --- no connection
        page.goto(URL + '?_task=mail')
        page.wait_for_selector('#messagelist tbody tr')
        ctx.set_offline(True)
        page.goto(URL + '?_task=addressbook')
        check('without a connection it says so', 'Sense connexió' in page.content(), page.title())
        check('the offline page keeps its style under the strict policy',
              page.evaluate("getComputedStyle(document.querySelector('a')).backgroundColor") != 'rgba(0, 0, 0, 0)')
        page.screenshot(path=f'{SHOTS}/4-offline.png')
        ctx.set_offline(False)
        page.goto(URL + '?_task=mail')
        page.wait_for_selector('#messagelist tbody tr')
        check('no JavaScript errors in the browser', not errors, errors)
        ctx.close()

        # --- as an installed app: the phone's back button, with close watchers
        # (Android) and without them (Safari, where the history does it)
        def installed(watchers):
            how = 'close watchers' if watchers else 'history'
            ctx = browser.new_context(**phone)
            ctx.add_init_script(STANDALONE)
            ctx.add_init_script(WATCHERS if watchers else NO_WATCHERS)
            page = ctx.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            login(page)

            def mail():
                # another page before the mail one: a "back" too many lands there
                page.goto(URL + '?_task=addressbook')
                page.wait_for_timeout(1000)
                page.goto(URL + '?_task=mail')
                page.wait_for_selector('#messagelist tbody tr')
                page.wait_for_timeout(1000)

            def back():
                # the request goes to the frame that has the focus
                page.evaluate("""() => { const at = document.activeElement;
                    let w = at && at.tagName === 'IFRAME' ? at.contentWindow : window;
                    if (!w.__watching || !w.__watching.size) w = window;
                    if (w.__watching && w.__watching.size) [...w.__watching].pop().requestClose(); else history.back(); }""")
                page.wait_for_timeout(1500)

            def on_list():
                return '_task=mail' in page.url and visible(page, 'list')

            def open_message():
                page.locator('#messagelist tbody tr .subject').first.click()
                page.wait_for_timeout(2000)

            def open_folders():
                page.locator('a.back-sidebar-button:visible').first.click()
                page.wait_for_timeout(1000)

            mail()
            page.screenshot(path=f'{SHOTS}/2-list.png')
            open_folders()
            opened = visible(page, 'sidebar')
            back()
            check('"back" closes the folders and stays in the mail', opened and on_list(), page.url)
            back()
            check('the next "back" leaves at once: no dead presses', '_task=addressbook' in page.url, page.url)

            mail()
            open_message()
            page.locator('#layout-content a.back-list-button:visible').first.click()
            page.wait_for_timeout(1500)
            back()
            check('after closing a message with the arrow, one "back" is enough', '_task=addressbook' in page.url, page.url)

            mail()
            for turn in (1, 2, 3):
                open_message()
                opened = visible(page, 'content')
                if turn == 1:
                    page.screenshot(path=f'{SHOTS}/3-message.png')
                back()
                check(f'{turn}: "back" from a message returns to the list', opened and on_list(), page.url)
            back()
            check('after three messages, one "back" leaves: nothing piles up', '_task=addressbook' in page.url, page.url)

            mail()
            open_folders()
            page.locator('#layout-sidebar a.back-list-button:visible').first.click()
            page.wait_for_timeout(1500)
            back()
            check('after closing the folders with the arrow, one "back" is enough', '_task=addressbook' in page.url, page.url)

            # --- menus and dialogs: one "back" closes one thing
            def tap(selector, wait=1200):
                page.locator(selector).locator('visible=true').first.click()
                page.wait_for_timeout(wait)

            def shown(selector):
                return page.locator(selector).locator('visible=true').count() > 0

            for name, button, menu in (('the ⋮ of the list', '#layout-list .header a.toolbar-menu-button', '.popover'),
                                       ('the main menu', '#layout-list .header a.task-menu-button', '#layout-menu.popover')):
                mail()
                tap(button)
                opened = shown(menu)
                back()
                check(f'"back" closes {name}', opened and not shown(menu) and on_list(), page.url)
                back()
                check(f'after {name}, the next "back" leaves', '_task=addressbook' in page.url, page.url)

            mail()
            tap('#layout-list .header a.task-menu-button')
            tap('#layout-menu a.cancel')
            back()
            check('a menu closed with its own cross leaves no dead press', '_task=addressbook' in page.url, page.url)

            mail()
            open_message()
            tap('#layout-content .header a.toolbar-menu-button')
            opened = shown('.popover')
            back()
            check('"back" closes the menu of a message and keeps the message',
                  opened and not shown('.popover') and visible(page, 'content'), page.url)
            back()
            check('and the next one returns to the list', on_list(), page.url)

            mail()
            tap('a.compose', 3000)
            tap('a.input-group-text.add.recipient', 2000)
            opened = shown('.ui-dialog')
            back()
            check('"back" closes a dialog and keeps the new message',
                  opened and not shown('.ui-dialog') and '_action=compose' in page.url, page.url)

            # --- the settings: their first screen is the side panel, which must let go
            mail()
            page.goto(URL + '?_task=settings')
            page.wait_for_timeout(2000)
            back()
            check('one "back" leaves the first screen of the settings', '_task=mail' in page.url, page.url)

            mail()
            page.goto(URL + '?_task=settings')
            page.wait_for_timeout(1500)
            tap('#settings-menu li.preferences a, #settings-menu a.preferences', 2500)
            tap('#sections-table tr', 2000)
            inside = visible(page, 'content')
            for _ in range(3):
                back()
            check('from a section of the settings, three "back" reach the mail', inside and '_task=mail' in page.url, page.url)

            # --- pages that have no button of their own to leave
            page.goto(URL + '?_task=settings&_action=about')
            page.wait_for_timeout(1500)
            check('the About page has a way back', shown('a.pwa-app-wayout'), page.url)
            tap('a.pwa-app-wayout', 2500)
            check('and it leads to the mail', '_task=mail' in page.url and '_action=about' not in page.url, page.url)
            check(f'no JavaScript errors in the app ({how})', not errors, errors)

            # --- the focus inside the message, where a tap leaves it
            mail()
            open_message()
            page.frame_locator('#messageframe, #layout-content iframe').locator('#messagebody').click()
            back()
            check('with the message touched, "back" returns to the list', on_list(), page.url)
            back()
            check('and the next one leaves', '_task=addressbook' in page.url, page.url)
            ctx.close()

        installed(True)
        print('--- without close watchers')
        installed(False)

        # --- the offer to install it, on an iPhone
        ctx = browser.new_context(**p.devices['iPhone 13'] | {'default_browser_type': 'chromium'})
        page = ctx.new_page()
        page.goto(URL)
        page.wait_for_selector('#pwa-app-hint', timeout=5000)
        check('an iPhone is told how to install it', 'pantalla d' in page.inner_text('#pwa-app-hint'), page.inner_text('#pwa-app-hint'))
        page.screenshot(path=f'{SHOTS}/5-iphone.png')
        page.click('#pwa-app-hint .pwa-app-close')
        page.reload()
        page.wait_for_timeout(1000)
        check('once closed, it does not come back', page.locator('#pwa-app-hint').count() == 0)
        ctx.close()

        # --- a computer: no bar
        ctx = browser.new_context(viewport={'width': 1280, 'height': 800})
        page = ctx.new_page()
        login(page)
        check('on a computer there is no bar', page.locator('#pwa-app-hint').count() == 0)
        page.screenshot(path=f'{SHOTS}/6-computer.png')
        browser.close()


run()
print(f'\n{sum(results)} right, {len(results) - sum(results)} wrong')
sys.exit(0 if all(results) else 1)
