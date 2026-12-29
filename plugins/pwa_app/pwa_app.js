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

    // The phone's "back" (the Android button or gesture) closes what is on top, one
    // thing each time: a dialog, a menu, the search options, an open message or the
    // folders. With nothing open it leaves the page, as always
    function backButton() {
        var list = document.getElementById('layout-list'),
            content = document.getElementById('layout-content'),
            sidebar = document.getElementById('layout-sidebar'),
            html = document.documentElement.classList,
            // Android's "back" reaches the page as a close request, without touching the
            // history. Where the browser has no such thing, a history step stands in for
            // each open thing ("depth" counts them)
            watchers = window.CloseWatcher ? [] : null,
            depth = 0, ignore = false, timer = null, trying = null, loading = null;

        function small() {
            return html.contains('layout-phone') || html.contains('layout-small');
        }

        // Menu buttons are links to "#something": each tap added a step to the history,
        // so "back" seemed to do nothing, or even left the message being read
        function noSteps(e) {
            var link = small() && e.target.closest && e.target.closest('a[href^="#"]');
            // links inside the text of a message keep working
            if (link && !link.closest('#messagebody, .message-part, .message-htmlpart')) e.preventDefault();
        }
        function arrived() {
            window.clearTimeout(loading);
            loading = null;
            later();
        }
        function watchFrame() {
            try { this.contentDocument.addEventListener('click', noSteps, true); } catch (e) {}
        }
        document.addEventListener('click', noSteps, true);
        $('#' + rcmail.env.contentframe).on('load', watchFrame).on('load', arrived).each(watchFrame);

        // Roundcube loads the message frame adding steps to the history too: in the
        // installed app the frame replaces its page
        var go = rcmail.location_href, frame = rcmail.show_contentframe;

        rcmail.location_href = function (url, target, isframe, replace) {
            if (small() && target && target !== window && target.frameElement
                && target.frameElement.id === this.env.contentframe) {
                replace = true;
                // the history step goes in before the frame loads: the entry left behind
                // keeps the frame empty, so stepping back never brings a closed message back
                if (!watchers && list && html.contains('layout-phone')) {
                    window.clearTimeout(loading);
                    loading = window.setTimeout(arrived, 15000);
                    step(1);
                }
            } else if (depth && !isframe && target === window
                && !/_download=|_action=(get|download|export)/.test(typeof url === 'string' ? url : $.param(url))) {
                // leaving with something open: the new page takes the place of our step
                depth = 0;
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
            if (!list || open(list)) return null;
            var panel = html.contains('layout-phone') && open(sidebar) ? sidebar
                : (open(content) ? content : null);
            // only if it leads back to the list: in the settings the side panel is
            // the first screen, and holding "back" there would trap the reader
            return panel && panel.querySelector('a.back-list-button') ? panel : null;
        }

        // what is open on the page, from the bottom up, and how to close each thing
        function layers() {
            var all = [], panel;

            function add(el, close) {
                all.push({el: el, close: close});
            }

            if (!small()) return all;
            if ((panel = deeper())) {
                add(panel, function () { $(panel).find('a.back-list-button').first().trigger('click'); });
            }
            $('#searchmenu:visible').each(function () {
                if (!this.closest('.popover')) {
                    add(this, function () { $('a.button.options:visible').last().each(function () { this.click(); }); });
                }
            });
            $('.popover:visible').each(function () {
                var el = this;
                add(el, function () {
                    var button = $(el).find(el.id === 'layout-menu' ? 'a.cancel' : '.popover-header a')[0];
                    button ? button.click() : $('[aria-describedby="' + el.id + '"]').popover('hide');
                });
            });
            $('.ui-dialog:visible').each(function () {
                var el = this;
                add(el, function () { $(el).find('.ui-dialog-content').dialog('close'); });
            });
            return all;
        }

        function top() {
            var all = layers();
            return all[all.length - 1] || null;
        }

        // one "back" closes one thing: the one on top
        function closeTop() {
            var found = top();
            window.clearTimeout(loading);
            loading = null;
            if (found) {
                trying = found.el;
                found.close();
            }
            // once it has closed, there may still be something underneath
            window.clearTimeout(timer);
            timer = null;
            later(450);
        }

        // one close watcher for each open thing, and one inside each frame, because the
        // request goes to the frame that has the focus
        function watch(count) {
            function watcher(Watcher, closed) {
                var w = new Watcher();
                w.onclose = function () {
                    closed(w);
                    closeTop();
                };
                return w;
            }

            while (watchers.length > count) watchers.pop().destroy();
            while (watchers.length < count) {
                watchers.push(watcher(window.CloseWatcher, function (w) {
                    watchers.splice(watchers.indexOf(w), 1);
                }));
            }

            $('iframe').each(function () {
                try {
                    var win = this.contentWindow;
                    if (count && !win.pwa_app_watcher && win.CloseWatcher) {
                        win.pwa_app_watcher = watcher(win.CloseWatcher, function () { win.pwa_app_watcher = null; });
                    } else if (!count && win.pwa_app_watcher) {
                        win.pwa_app_watcher.destroy();
                        win.pwa_app_watcher = null;
                    }
                } catch (e) {}
            });
        }

        function step(wanted) {
            while (depth < wanted) window.history.pushState({pwa_app: ++depth}, '');
        }

        // how many of our steps are under the current history entry
        function level() {
            return (window.history.state && window.history.state.pwa_app) || 0;
        }

        // take our steps out of the history
        function unwind() {
            var steps = level();
            depth = 0;
            if (steps) {
                ignore = true;
                window.history.go(-steps);
            }
        }

        function sync() {
            timer = null;
            var all = layers(), now = all[all.length - 1];
            if (!now || now.el !== trying) trying = null;
            // something that did not close when asked is not held again:
            // the next "back" leaves the page
            if (watchers) {
                watch(trying ? 0 : all.length);
            } else if (now && !trying) {
                step(all.length);
            } else if (!now && depth && !loading) {
                // everything closed with the webmail's own buttons. With something still
                // open the spare step stays: going back would reload the message frame
                unwind();
            }
        }

        function later(wait) {
            if (!timer) timer = window.setTimeout(sync, wait || 150);
        }

        if (!watchers) {
            window.addEventListener('popstate', function () {
                var at = level(), back = at < depth;
                depth = at;
                if (ignore) ignore = false;
                else if (back) closeTop();
            });

            // back on an old step of ours, coming from another page: step over it
            if (level()) {
                if (top()) depth = level();
                else unwind();
            }
        }

        new MutationObserver(function () { later(); }).observe(document.body,
            {subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'style']});
        // a frame that finishes loading changes nothing in this page: listen for it
        document.addEventListener('load', function (e) {
            if (e.target.tagName === 'IFRAME') later();
        }, true);
        later();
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
        var small = $('html').is('.layout-phone') || (installed && $('html').is('.layout-small'));
        var stuck = rcmail.env.action === 'about' || $('body').is('.task-error');
        if (!small || !stuck || $('.pwa-app-wayout').length) return;

        $('body').addClass('pwa-app-stuck');
        $('<a class="pwa-app-wayout" href="./?_task=mail">').text('‹ ' + rcmail.gettext('pwa_app.backtomail')).appendTo(document.body);
    }

    // Buttons that are only an icon, and fields without a label, have no name:
    // a screen reader says nothing
    function names() {
        var list = [
            ['a.button.task-menu-button', 'menu'], ['a.button.back-sidebar-button', 'folders'],
            ['a.button.back-list-button', 'back'], ['a.button.toolbar-menu-button', 'moreactions'],
            ['a.button.toolbar-list-button', 'listoptions'], ['.floating-action-buttons a', 'compose'],
            ['a.dropdown', 'moreactions']
        ];
        $.each(list, function (i, item) {
            $(item[0]).each(function () {
                // a button that is not shown yet reports the text the style will hide later
                if (this.getAttribute('aria-label') || (this.offsetWidth && $.trim(this.innerText))) return;
                this.setAttribute('aria-label',
                    this.title || $.trim(this.textContent) || rcmail.gettext('pwa_app.' + item[1]));
            });
        });
        $('#composebody').not('[aria-label]').attr('aria-label', rcmail.gettext('pwa_app.messagetext'));
        $('.recipient-input input').not('[aria-label]').each(function () {
            var label = $.trim($(this).closest('.form-group').children('label').first().text());
            if (label) this.setAttribute('aria-label', label);
        });
    }

    // Android: the webmail forbids zooming with two fingers. iPhones allow it anyway,
    // and there the same limit stops the page jumping when a field is tapped
    function zoom() {
        var meta = $('meta[name="viewport"]');
        if (!/Android/.test(navigator.userAgent) || !meta.length) return;
        meta.attr('content', meta.attr('content').replace(/,?\s*(maximum-scale|user-scalable)\s*=\s*[^,;\s]+/g, ''));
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

    // Device password: the installed app asks to stay signed in. With mailboxes already
    // kept, this page adds one more, or leads back to them
    function deviceLogin() {
        var user = $('#rcmloginuser'), form = user.closest('form'), adding = !!rcmail.env.pwa_app_adding;
        if (!user.length || !rcmail.env.pwa_app_device) return;

        if (installed || adding) {
            $('<input type="hidden" name="_pwa_keep" value="1">').appendTo(form);
            $('<p class="pwa-app-note">').text(rcmail.gettext(adding ? 'pwa_app.addnote' : 'pwa_app.devicenote')).appendTo(form);
        }
        if (adding) $('<input type="hidden" name="_pwa_add" value="1">').appendTo(form);
        if (rcmail.env.pwa_app_saved) {
            $('<p class="pwa-app-note">').append($('<a href="./">').text('‹ ' + rcmail.gettext('pwa_app.backtoaccounts')))
                .appendTo(form);
        }
    }

    // Several mailboxes in the app: where the address was, a list to go from one to
    // another, to add one or to take one out. Each one has its own device password
    function accounts() {
        var list = rcmail.env.pwa_app_accounts, current = rcmail.env.pwa_app_account;
        if (!list || !list.length || rcmail.env.task !== 'mail' || rcmail.env.action) return;

        var select = $('<select class="pwa-app-accounts">').attr('aria-label', rcmail.gettext('pwa_app.account')),
            name = '';

        $.each(list, function (i, account) {
            $('<option>').val(account.id).text(account.name).appendTo(select);
            if (account.id === current) name = account.name;
        });
        $('<option value="+">').text(rcmail.gettext('pwa_app.addaccount')).appendTo(select);
        if (list.length > 1) $('<option value="-">').text(rcmail.gettext('pwa_app.removeaccount')).appendTo(select);
        select.val(current);

        // a real form post, with the token of the session
        function ask(what, account) {
            var form = $('<form method="post" action="./?_task=mail&_action=plugin.pwa_app_account">').hide();
            $.each({_token: rcmail.env.request_token, _do: what, _account: account || ''}, function (key, value) {
                $('<input type="hidden">').attr('name', key).val(value).appendTo(form);
            });
            rcmail.set_busy(true, 'loading');
            form.appendTo(document.body)[0].submit();
        }

        select.on('change', function () {
            var value = this.value;
            if (value === '+') {
                select.val(current);
                ask('add');
            } else if (value === '-') {
                select.val(current);
                // as an element, not as a string: a dialog reads strings as HTML
                var question = rcmail.gettext('pwa_app.removeconfirm').replace('$name', function () { return name; });
                rcmail.confirm_dialog($('<p>').text(question), 'pwa_app.remove', function () { ask('remove'); }, {button_class: 'delete'});
            } else if (value !== current) {
                ask('switch', value);
            }
        });

        // the skin may have moved the address to another bar: the list goes with it
        var title = $('.header-title.username').first();
        if (title.length) {
            title.empty().addClass('pwa-app-accounts-title').append(select);
        } else {
            $('#layout-sidebar > .header').first().append(select);
        }
    }

    // for the rules of the themes
    if (rcmail.env.pwa_app_theme) $('html').addClass('pwa-app-theme-' + rcmail.env.pwa_app_theme);
    if (installed) $('html').addClass('pwa-app-installed');

    $(function () {
        colour();
        if (rcmail.env.task === 'login') deviceLogin();
        accounts();
        new MutationObserver(colour).observe(document.documentElement, {attributes: true, attributeFilter: ['class']});
        hint();
        resume();
        zoom();
        // after the skin has made its buttons, and again when it makes more
        var naming = null;
        window.setTimeout(function () {
            wayOut();
            names();
            new MutationObserver(function () {
                if (!naming) naming = window.setTimeout(function () { naming = null; names(); }, 300);
            }).observe(document.body, {subtree: true, childList: true});
        }, 300);
        if (rcmail.env.action === 'compose') window.setTimeout(sendLater, 0);
        if (rcmail.env.action === 'compose') closeCompose();
        // after the skin has arranged its panels
        if (installed && rcmail.env.pwa_app_back) window.setTimeout(backButton, 0);
    });
})();
