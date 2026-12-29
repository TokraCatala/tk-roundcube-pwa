/* pwa_app: makes the webmail behave as an app. License: GPL-3.0-or-later */
(function () {
    'use strict';

    if (window.parent !== window || !window.rcmail) return;

    if ('serviceWorker' in navigator && window.isSecureContext) {
        navigator.serviceWorker.register('./?_task=login&_pwa=sw').catch(function () {});
    }

    var installed = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
    var prompt = null;

    window.addEventListener('beforeinstallprompt', function (e) {
        e.preventDefault();
        prompt = e;
        hint();
    });
    window.addEventListener('appinstalled', function () {
        $('#pwa-app-hint').remove();
    });

    function stored(key, value) {
        try {
            if (value === undefined) return window.localStorage.getItem(key);
            window.localStorage.setItem(key, value);
        } catch (e) { return null; }
    }

    // A bar, on phones and tablets only, that offers to install the app
    function hint() {
        var ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

        // never on top of a message being read or written
        var page = rcmail.env.task === 'login' || (rcmail.env.task === 'mail' && !rcmail.env.action);

        if (!page || !rcmail.env.pwa_app_hint || installed || stored('pwa_app_hint') || $('#pwa-app-hint').length
            || !window.matchMedia('(pointer: coarse)').matches || !(prompt || ios)) {
            return;
        }

        var bar = $('<div id="pwa-app-hint" role="region">').attr('aria-label', rcmail.gettext('pwa_app.install')),
            text = $('<span>').text(rcmail.gettext(prompt ? 'pwa_app.installtext' : 'pwa_app.installios').replace('$name', rcmail.env.pwa_app_name)),
            close = $('<button type="button" class="pwa-app-close">').text('×').attr('aria-label', rcmail.gettext('pwa_app.notnow'))
                .on('click', function () { stored('pwa_app_hint', '1'); bar.remove(); });

        bar.append(text);
        if (prompt) {
            bar.append($('<button type="button" class="pwa-app-install">').text(rcmail.gettext('pwa_app.install'))
                .on('click', function () {
                    var p = prompt;
                    prompt = null;
                    bar.remove();
                    p.prompt();
                }));
        }
        bar.append(close).appendTo(document.body);
    }

    // The browser's bar takes the colour of the theme, and follows the dark mode of the webmail
    function colour() {
        var meta = $('meta[name="theme-color"]'), dark = $('html').hasClass('dark-mode'),
            light = rcmail.env.pwa_app_color, night = rcmail.env.pwa_app_color_dark;

        if (!meta.length && light) meta = $('<meta name="theme-color">').attr('content', light).appendTo('head');

        meta.each(function () {
            if (this.getAttribute('data-light') === null) this.setAttribute('data-light', this.content);
            var value = dark ? (night || '#21292c') : (light || this.getAttribute('data-light'));
            if (this.content !== value) this.content = value;
        });
    }

    // The phone's "back" (the Android button or the swipe) closes an open message
    // or the folders, and returns to the list. Roundcube loads the message frame
    // adding steps to the history, so "back" behaved differently each time: in the
    // installed app the frame replaces its page, and only one step is kept per panel
    function backButton() {
        var list = document.getElementById('layout-list'),
            content = document.getElementById('layout-content'),
            sidebar = document.getElementById('layout-sidebar'),
            html = document.documentElement.classList,
            pushed = false, ignore = false;

        if (!list) return;

        function small() {
            return html.contains('layout-phone') || html.contains('layout-small');
        }

        var go = rcmail.location_href, frame = rcmail.show_contentframe;

        rcmail.location_href = function (url, target, isframe, replace) {
            if (small() && target && target !== window && target.frameElement
                && target.frameElement.id === this.env.contentframe) {
                replace = true;
            }
            return go.call(this, url, target, isframe, replace);
        };

        rcmail.show_contentframe = function (show) {
            var win = !show && small() && this.get_frame_window(this.env.contentframe);
            if (win && win.location.href.indexOf(this.env.blankpage) < 0) {
                win.stop();
                win.location.replace(this.env.blankpage);
                this.unlock_frame();
                delete this.preview_id;
                return;
            }
            return frame.call(this, show);
        };

        function open(panel) {
            return panel && !panel.classList.contains('hidden');
        }

        // the panel that is on top of the list, if any
        function deeper() {
            if (!small() || open(list)) return null;
            if (html.contains('layout-phone') && open(sidebar)) return sidebar;
            return open(content) ? content : null;
        }

        function sync() {
            var panel = deeper();
            if (panel && !pushed) {
                pushed = true;
                window.history.pushState({pwa_app: 1}, '');
            } else if (!panel && pushed) {
                // closed with the webmail's own buttons: take our step out of the history
                pushed = false;
                if (window.history.state && window.history.state.pwa_app) {
                    ignore = true;
                    window.history.back();
                }
            }
        }

        window.addEventListener('popstate', function () {
            if (ignore) {
                ignore = false;
                return;
            }
            var panel = deeper();
            pushed = false;
            if (panel) {
                $(panel).find('a.back-list-button').first().trigger('click');
            }
        });

        var observer = new MutationObserver(sync);
        [list, content, sidebar].forEach(function (el) {
            if (el) observer.observe(el, {attributes: true, attributeFilter: ['class']});
        });
        sync();
    }

    // "Send later" (plugin si_send_later): on small screens Roundcube hides the row
    // of the form where its button is, so it is moved to the bar at the bottom
    function sendLater() {
        var button = $('a.si-send-later');
        if (!button.length) return;

        var home = button.parent(), next = button.next();

        function place() {
            var small = $('html').is('.layout-phone, .layout-small'),
                bar = $('#layout-content .footer .buttons').first();

            if (small && bar.length && bar.find('a.send').length && !button.parent().is(bar)) {
                button.removeClass('btn btn-secondary').addClass('button pwa-app-later').appendTo(bar);
                button.find('.inner').text(rcmail.gettext('pwa_app.later'));
            } else if (!small && button.parent().is(bar)) {
                button.removeClass('button pwa-app-later').addClass('btn btn-secondary');
                button.find('.inner').text(button.attr('title'));
                next.length ? button.insertBefore(next) : button.appendTo(home);
            }
        }

        // the bar is filled after the page is ready, and again if the screen turns
        var content = document.getElementById('layout-content');
        if (content) {
            new MutationObserver(place).observe(content, {childList: true, subtree: true});
        }
        $(window).on('resize', function () { setTimeout(place, 200); });
        setTimeout(place, 0);
    }

    // Phones and tablets: a way out of a message being written, opened by mistake or not.
    // The webmail itself asks before throwing away what has been written
    function closeCompose() {
        var header = $('#layout-content > .header').first();
        if (!header.length || header.find('.pwa-app-close-compose').length) return;

        var label = rcmail.gettext('pwa_app.closecompose');
        $('<a class="button icon pwa-app-close-compose" href="#" role="button">')
            .attr({title: label, 'aria-label': label})
            .append($('<span class="inner">').text(label))
            .on('click', function (e) {
                e.preventDefault();
                rcmail.command('switch-task', 'mail', this, e);
            })
            .prependTo(header);
    }

    // Pages the webmail leaves without any button to get out ("About", errors):
    // in the installed app there is no address bar, so they get one
    function wayOut() {
        var phone = $('html').is('.layout-phone') || (installed && $('html').is('.layout-small'));
        var stuck = rcmail.env.action === 'about' || $('body').is('.task-error') || $('.messageerror, #message-error').length;
        if (!phone || !stuck || $('.pwa-app-wayout').length) return;

        $('<a class="pwa-app-wayout" href="./?_task=mail">').text('‹ ' + rcmail.gettext('pwa_app.backtomail')).prependTo(document.body);
    }

    // Buttons that are only an icon have no name: a screen reader says nothing
    function names() {
        var list = {
            'task-menu-button': 'menu', 'back-sidebar-button': 'folders', 'back-list-button': 'back',
            'toolbar-menu-button': 'moreactions', 'toolbar-list-button': 'listoptions', 'compose': 'compose'
        };
        $.each(list, function (cls, label) {
            $('a.button.' + cls + ', .floating-action-buttons a.' + cls).each(function () {
                if (!this.getAttribute('aria-label') && !$.trim(this.innerText)) {
                    this.setAttribute('aria-label', this.title || rcmail.gettext('pwa_app.' + label));
                }
            });
        });
    }

    // The phone's "back" closes the menu that is open, as the person expects
    function closeMenus() {
        window.addEventListener('popstate', function () {
            if ($('html').is('.layout-phone, .layout-small')) {
                $('.popover:visible a.cancel, #layout-menu.popover:visible a.cancel').first().trigger('click');
            }
        });
    }

    // Coming back to the app: look for new mail at once
    function resume() {
        var left = 0;
        document.addEventListener('visibilitychange', function () {
            if (document.visibilityState === 'hidden') {
                left = Date.now();
            } else if (left && Date.now() - left > 30000 && rcmail.env.task === 'mail' && rcmail.env.mailbox && !rcmail.env.action) {
                rcmail.command('checkmail');
            }
        });
    }

    // Device password: the installed app asks to stay signed in
    function deviceLogin() {
        var user = $('#rcmloginuser'), form = user.closest('form');
        if (!user.length || !rcmail.env.pwa_app_device) return;

        if (installed) {
            $('<input type="hidden" name="_pwa_keep" value="1">').appendTo(form);
            $('<p class="pwa-app-note">').text(rcmail.gettext('pwa_app.devicenote')).appendTo(form);
        }
    }

    // for the rules of the themes
    if (rcmail.env.pwa_app_theme) $('html').addClass('pwa-app-theme-' + rcmail.env.pwa_app_theme);
    if (installed) $('html').addClass('pwa-app-installed');

    $(function () {
        colour();
        if (rcmail.env.task === 'login') deviceLogin();
        new MutationObserver(colour).observe(document.documentElement, {attributes: true, attributeFilter: ['class']});
        hint();
        resume();
        closeMenus();
        // after the skin has made its buttons
        window.setTimeout(function () { wayOut(); names(); }, 300);
        if (rcmail.env.action === 'compose') window.setTimeout(sendLater, 0);
        if (rcmail.env.action === 'compose') closeCompose();
        // after the skin has arranged its panels
        if (installed && rcmail.env.pwa_app_back) window.setTimeout(backButton, 0);
    });
})();
