# -*- coding: utf-8 -*-
from __future__ import print_function
from test_dashboard import Geometry, Session, setup
from xml.etree import ElementTree as ET


def test_intro(runtime, modern, main):
    from Plugins.SystemPlugins.PanelAIO.ui import startup
    session = Session()
    setting = startup.startup_intro_setting()
    original_asset = startup._ART
    original_seed = runtime.channel_startup_seed
    original_deps = startup.ModernLoadingScreen._deps_present
    original_clock, original_thread = startup._clock, runtime.Thread
    now, jobs = [0.0], []
    good = ('AIO Team today', 'archive:https://example.test/good.zip')
    bad = ('Broken', 'archive:https://example.test/bad.zip')

    class Thread(object):
        def __init__(self, target, args=()):
            self.job = (target, args)
        def start(self):
            jobs.append(self.job)

    def open_start():
        now[0] = 0.0
        main.open_main(session)
        assert session.last[0] is modern.ModernLoadingScreen
        callback = session.callback
        loading = session.activate_last_dialog()
        loading.start_loading_process()
        return loading, callback

    try:
        runtime.Thread = Thread
        startup._clock = lambda: now[0]
        startup.ModernLoadingScreen._deps_present = lambda self: True
        runtime.channel_startup_seed = lambda: {
            'repo_lists': [], 's4a_lists_full': [], 'channel_status': {},
            'channel_loading': True, 'channel_refresh_pending': True}
        for dims in ((720, 576), (1280, 720), (1920, 1080), (3840, 2160)):
            Geometry.dims = dims
            count = len(jobs)
            loading, callback = open_start()
            assert len(jobs) == count + 2
            skin = ET.fromstring(loading.skin)
            assert skin.get('size') == '%d,%d' % dims and skin.get('flags') == 'wfNoBorder'
            assert loading['brand'].instance.path.endswith('aio_panel.png')
            assert not loading['fallback'].visible and not loading['message'].visible
            assert loading['progress'].value_range == (0, 100)
            assert loading['progress'].value < 100 and not hasattr(loading, 'result')
            assert '8 s' in loading['phase'].getText()
            job = loading._job
            job._apply_provider_refresh('repo_lists', [bad, good], {bad[1]: 'invalid', good[1]: 'checking'}, False)
            assert '1/2' in loading['phase'].getText()
            timer = loading._timer
            for i in range(34):
                now[0] += 0.08
                timer.callback[0]()
            assert loading['progress'].value < 100 and not hasattr(loading, 'result')
            assert '6 s' in loading['phase'].getText()
            job._apply_provider_refresh('repo_lists', [bad, good], {good[1]: 'available'}, False)
            assert loading['progress'].value == 100 and not timer.active()
            data = loading.result[0]
            assert data['channel_loading'] and data['_startup_catalogue'] is job
            assert data['channel_status'][bad[1]] == 'invalid' and job.listener is None
            callback(*loading.result)
            assert session.last[:2] == (modern.ModernPanelAIO, (data,))
            panel = session.activate_last_dialog()
            assert panel._current_item()[1] == good[1]
            panel._start_startup_refresh()
            assert len(jobs) == count + 3  # only optional data, no second catalogue scan
            job._apply_provider_refresh('repo_lists', [bad, good], {}, True)
            job._apply_provider_refresh('s4a_lists_full', [], {}, True)
            assert not panel.fetched_data_cache['channel_loading']
            panel._stop_health_timer()
            assert job.listener is None

        # A ready source still leaves time to see the animated title.
        early, _ = open_start()
        early._job._apply_provider_refresh('repo_lists', [good], {good[1]: 'available'}, True)
        assert not hasattr(early, 'result')
        for _ in range(startup._TICKS):
            early._tick()
        assert early.result[0]['channel_status'][good[1]] == 'available'

        unavailable, _ = open_start()
        unavailable._job._apply_provider_refresh('repo_lists', [bad], {bad[1]: 'invalid'}, True)
        unavailable._job._apply_provider_refresh('s4a_lists_full', [], {}, True)
        for _ in range(startup._TICKS):
            unavailable._tick()
        assert not unavailable.result[0]['channel_loading']
        assert unavailable.result[0]['channel_status'][bad[1]] == 'invalid'

        timed, _ = open_start()
        now[0] += startup._MAX_WAIT
        timed._tick()
        assert timed.result[0]['channel_loading']  # scan continues in the panel
        assert not timed.result[0]['channel_status']
        assert timed['progress'].value == 100

        waiting, callback = open_start()
        waiting['intro_actions'].actions['ok']()
        assert waiting.result[0]['_startup_catalogue'] is not None
        callback(*waiting.result)
        assert session.last[0] is modern.ModernPanelAIO

        aborted, callback = open_start()
        aborted_job = aborted._job
        aborted['intro_actions'].actions['cancel']()
        aborted_job._apply_provider_refresh('repo_lists', [good], {good[1]: 'available'}, True)
        assert aborted_job.listener is None
        assert aborted.result == (None,)
        callback(*aborted.result)
        assert session.last[0] is modern.ModernLoadingScreen

        startup._ART = '/missing-aio-panel-title.png'
        missing, callback = open_start()
        assert missing['fallback'].visible and missing._timer is not None
        missing['intro_actions'].actions['ok']()
        assert missing.result[0]['channel_loading']

        setting.value = False
        count = len(jobs)
        disabled, callback = open_start()
        assert disabled._timer is None and not disabled._intro_active
        assert ET.fromstring(disabled.skin).find("widget[@name='brand']") is None
        assert 'channel_refresh_pending' in disabled.result[0] and len(jobs) == count
    finally:
        startup._ART = original_asset
        startup._clock = original_clock
        runtime.Thread = original_thread
        runtime.channel_startup_seed = original_seed
        startup.ModernLoadingScreen._deps_present = original_deps
        setting.value = True
        Geometry.dims = (1280, 720)


def test_seamless_handoff(runtime, modern, main):
    """Model the Enigma2 modal stack and application of a slow menu skin."""
    from Plugins.SystemPlugins.PanelAIO.ui import startup
    from test_dashboard import Timer
    scheduled = []
    original_timer = runtime.reactor.callLater
    original_seed = runtime.channel_startup_seed
    original_deps = startup.ModernLoadingScreen._deps_present
    setting = startup.startup_intro_setting()

    class StackSession(Session):
        def __init__(self):
            self.visits = []
            self.current_dialog = None
            self.in_exec = True
            self.abort_construction = False

        def intro(self):
            main.open_main(self)
            intro = self.activate_last_dialog()
            self.current_dialog = intro
            intro.visible = True
            self.visits.append('intro')
            intro.hide = lambda: setattr(intro, 'visible', False)
            intro.show = lambda: setattr(intro, 'visible', True)

            def close(*values):
                intro.result = values
                self.current_dialog = None
                self.visits.append('TV')
                self.callback(*values)

            intro.close = close
            intro.start_loading_process()
            return intro

        def instantiateDialog(self, cls, data):
            assert cls is modern.ModernPanelAIO
            assert self.current_dialog.visible
            self.visits.append('construct/apply skin under intro')
            if self.abort_construction:
                raise RuntimeError('test skin creation failure')
            panel = cls(self, data)
            for cb in panel.onLayoutFinish:
                cb()
                assert self.current_dialog.visible
            return panel

        def execDialog(self, dialog):
            assert not self.current_dialog.visible
            self.parent = self.current_dialog
            self.current_dialog = dialog
            dialog.isTmp = False
            dialog.callback = None
            dialog.execBegin()
            self.visits.append('menu')

        def finish(self):
            panel = self.current_dialog
            assert panel.isTmp and panel.callback is not None
            for cb in panel.onClose:
                cb()
            self.current_dialog = self.parent
            assert not self.current_dialog.visible
            panel.callback()

        def open(self, *args, **kwargs):
            raise AssertionError('close-then-open would show TV first')

    def fake_call_later(delay, fn, *args):
        timer = Timer()
        if delay == 0:
            scheduled.append((timer, fn, args))
        return timer

    def next_gui_event():
        timer, fn, args = scheduled.pop(0)
        if timer.active():
            timer.cancel()
            fn(*args)

    try:
        runtime.reactor.callLater = fake_call_later
        runtime.channel_startup_seed = lambda: {
            'repo_lists': [], 's4a_lists_full': [], 'channel_status': {},
            'channel_loading': True, 'channel_refresh_pending': True}
        startup.ModernLoadingScreen._deps_present = lambda self: True
        setting.value = True
        original_start = runtime.ChannelCatalogueRefresh.start
        runtime.ChannelCatalogueRefresh.start = lambda self: self.data.pop('channel_refresh_pending')
        try:
            session = StackSession()
            intro = session.intro()
            intro['intro_actions'].actions['ok']()
            assert intro.visible and session.visits == ['intro']
            assert 'Otwieranie' in intro['phase'].getText()
            # Simulate another modal (for example a dependency prompt) briefly
            # covering the intro before the deferred GUI callback.
            session.current_dialog = object()
            next_gui_event()
            assert session.visits == ['intro'] and not scheduled
            session.current_dialog = intro
            for cb in intro.onExecBegin:
                cb()
            next_gui_event()
            assert session.visits == ['intro', 'construct/apply skin under intro', 'menu']
            session.finish()
            assert session.visits[-2:] == ['menu', 'TV']

            session = StackSession()
            intro = session.intro()
            row = ('AIO Team ready', 'archive:https://example.test/ready.zip')
            intro._job._apply_provider_refresh('repo_lists', [row], {row[1]: 'available'}, True)
            for _ in range(startup._TICKS):
                intro._tick()
            assert intro.visible and session.visits == ['intro']
            next_gui_event()
            assert session.current_dialog._current_item()[1] == row[1]
            assert session.visits == ['intro', 'construct/apply skin under intro', 'menu']
            session.finish()

            session = StackSession()
            intro = session.intro()
            intro['intro_actions'].actions['ok']()
            intro['intro_actions'].actions['cancel']()
            next_gui_event()
            assert session.visits == ['intro', 'TV']

            session = StackSession()
            session.abort_construction = True
            intro = session.intro()
            intro['intro_actions'].actions['ok']()
            next_gui_event()
            assert intro.visible and 'Nie można' in intro['phase'].getText()
            intro['intro_actions'].actions['cancel']()
            assert session.visits[-1] == 'TV'
        finally:
            runtime.ChannelCatalogueRefresh.start = original_start
    finally:
        runtime.reactor.callLater = original_timer
        runtime.channel_startup_seed = original_seed
        startup.ModernLoadingScreen._deps_present = original_deps
        setting.value = True


def test_card(runtime, modern):
    from Plugins.SystemPlugins.PanelAIO.data.owned_projects import PROJECTS
    session = Session()
    panel = modern.ModernPanelAIO(session, {})
    action = next(p[3] for p in PROJECTS if p[0] == 'NeoRadio')
    requested = []
    panel._request_project_status = lambda action, callback=None: requested.append((action, callback))
    for fn in panel.onLayoutFinish:
        fn()
    target = next((ti, ri) for ti, (_, rows) in enumerate(panel.tabs)
                  for ri, (_, a) in enumerate(rows) if a == action)
    panel.switch_tab(target[0])
    panel['menu'].moveToIndex(target[1])
    panel._focus = 'menu'
    panel.open_support()
    assert session.last[0] is modern.ProjectInfoScreen
    card = session.activate_last_dialog()
    request_action, received = requested[-1]
    assert request_action == action and received is not None
    original = modern.project_status.status_details
    try:
        modern.project_status.status_details = lambda state, lang: state['sample']
        received({'sample': '3.0 test metadata'})
        assert '3.0 test metadata' in card['text'].getText()
        for fn in card.onClose:
            fn()
        received({'sample': 'late response'})
        assert 'late response' not in card['text'].getText()
    finally:
        modern.project_status.status_details = original


def test_catalogue_refresh(runtime, modern):
    from Plugins.SystemPlugins.PanelAIO.core import list_health
    import datetime
    today = datetime.date.today().isoformat()
    cached = ('Cached (' + today + ')', 'archive:https://example.test/slow.zip')
    newest = ('Newest (' + today + ')', 'archive:https://example.test/good.zip')
    bad = ('Bad (' + today + ')', 's4archive:https://example.test/bad.zip')
    threads, callbacks, installed = [], [], []

    class Thread(object):
        def __init__(self, target, args=()):
            self.job = (target, args)
        def start(self):
            threads.append(self.job)

    def checker(url, timeout, deadline):
        if url.endswith('slow.zip'):
            raise IOError('offline')
        if url.endswith('bad.zip'):
            raise list_health.InvalidArchive('bad CRC')
        return True

    state = list_health.inspect_lists([cached, newest, bad], checker=checker)
    assert state == {cached[1][8:]: 'unavailable', newest[1][8:]: 'available', bad[1][10:]: 'invalid'}
    old = (runtime.Thread, runtime.reactor.callFromThread, runtime._get_lists_from_repo_sync,
           runtime._get_s4aupdater_lists_dynamic_sync, list_health.probe, runtime.install_archive)
    try:
        runtime.Thread = Thread
        runtime.reactor.callFromThread = lambda fn, *args: callbacks.append((fn, args))
        runtime._get_lists_from_repo_sync = lambda cache_only=False: [cached] if cache_only else [newest, cached]
        runtime._get_s4aupdater_lists_dynamic_sync = lambda cache_only=False: [bad] if cache_only else []
        list_health.probe = checker
        runtime.install_archive = lambda *a, **k: installed.append(a)
        session = Session()
        panel = modern.ModernPanelAIO(session, runtime.channel_startup_seed())
        assert panel._current_item()[1] == 'SEPARATOR'
        panel._start_startup_refresh()
        assert len(threads) == 3 and not callbacks
        panel._start_startup_refresh()
        assert len(threads) == 3
        panel.ok_pressed()
        assert not installed
        for fn, args in threads[:2]:
            fn(*args)
        assert panel._current_item()[1] == 'SEPARATOR' and callbacks
        for fn, args in callbacks:
            fn(*args)
            # Unavailable and corrupt archives must never appear, not even
            # while cached sources are being resolved.
            visible = [a for _, rows in panel.tabs for _, a in rows]
            assert cached[1] not in visible and bad[1] not in visible
        assert panel._current_item()[1] == newest[1]
        assert not panel.fetched_data_cache['channel_loading']
        assert panel.fetched_data_cache['channel_status'] == {
            cached[1]: 'unavailable', newest[1]: 'available', bad[1]: 'invalid'}
        for name, action in [cached, bad]:
            panel.execute_action(name, action)
        assert not installed
        panel.execute_action(*newest)
        assert len(installed) == 1
        panel._focus = 'sidebar'
        panel.switch_tab(1)
        before = (panel.tabs[1][0], panel._focus)
        panel._apply_optional_refresh({'available_skins': []})
        assert (panel.tabs[panel.active_tab][0], panel._focus) == before
        panel._stop_health_timer()
        original_tabs = panel.tabs
        panel._apply_provider_refresh('repo_lists', [], {}, True)
        assert panel.tabs is original_tabs

        runtime._get_lists_from_repo_sync = lambda cache_only=False: []
        runtime._get_s4aupdater_lists_dynamic_sync = lambda cache_only=False: []
        empty_panel = modern.ModernPanelAIO(Session(), runtime.channel_startup_seed())
        assert 'Sprawdzam' in empty_panel._current_item()[0]
        empty_panel._catalogue_pending = set(('repo_lists', 's4a_lists_full'))
        empty_panel._apply_provider_refresh('repo_lists', [], {}, True)
        empty_panel._apply_provider_refresh('s4a_lists_full', [], {}, True)
        assert 'Brak zweryfikowanych list' in empty_panel._current_item()[0]
        # Real workers, deterministic slow peer. A valid row must become
        # selectable before that peer responds; no unverified row may surface.
        import threading
        from time import time
        runtime.Thread = threading.Thread
        queued = []
        runtime.reactor.callFromThread = lambda fn, *args: queued.append((fn, args))
        slow_started, slow_release, finished = (threading.Event() for i in range(3))

        def controlled(url, timeout, deadline):
            if url.endswith('slow.zip'):
                slow_started.set()
                slow_release.wait(5)
                raise IOError('offline')
            return True

        runtime._get_lists_from_repo_sync = lambda cache_only=False: [newest, cached]
        list_health.probe = controlled
        progressive = modern.ModernPanelAIO(Session(), runtime.channel_startup_seed())
        progressive._catalogue_pending = set(('repo_lists', 's4a_lists_full'))

        def run_provider():
            try:
                progressive._refresh_provider('repo_lists', runtime._get_lists_from_repo_sync, [])
            finally:
                finished.set()

        thread = threading.Thread(target=run_provider)
        thread.daemon = True
        thread.start()
        try:
            assert slow_started.wait(3)
            deadline = time() + 3
            while len(queued) < 2 and time() < deadline:
                finished.wait(.01)
            assert len(queued) >= 2 and not finished.is_set()
            for fn, args in queued[:2]:
                fn(*args)
            assert progressive._current_item()[1] == newest[1]
            assert progressive.fetched_data_cache['channel_status'][cached[1]] == 'checking'
            assert progressive.fetched_data_cache['channel_loading']
            assert cached[1] not in [a for _, rows in progressive.tabs for _, a in rows]
        finally:
            slow_release.set()
            thread.join(6)
        assert finished.is_set()
        for fn, args in queued[2:]:
            fn(*args)
        assert progressive.fetched_data_cache['channel_status'][cached[1]] == 'unavailable'
    finally:
        (runtime.Thread, runtime.reactor.callFromThread, runtime._get_lists_from_repo_sync,
         runtime._get_s4aupdater_lists_dynamic_sync, list_health.probe, runtime.install_archive) = old


def main():
    setup()
    from Plugins.SystemPlugins.PanelAIO import runtime
    from Plugins.SystemPlugins.PanelAIO.ui import modern, main as panel_entry
    test_intro(runtime, modern, panel_entry)
    test_seamless_handoff(runtime, modern, panel_entry)
    test_card(runtime, modern)
    test_catalogue_refresh(runtime, modern)
    assert runtime._self_update_version_key('18.2.1') < runtime._self_update_version_key('18.2.2~rc1')
    assert runtime._self_update_version_key('18.2.2~rc1') < runtime._self_update_version_key('18.2.2')
    assert runtime._self_update_version_key('18.2.2') < runtime._self_update_version_key('18.2.2-r1')
    assert runtime._self_update_version_key('18.2.2-r1') < runtime._self_update_version_key('18.2.2-r2')
    assert runtime._self_update_version_key('18.2.2-r2') < runtime._self_update_version_key('18.2.2-r3')
    assert runtime._self_update_version_key('18.2.2-r3') < runtime._self_update_version_key('18.2.2-r4')
    assert runtime._self_update_version_key('18.2.2-r5') < runtime._self_update_version_key('18.2.2-r6')
    assert runtime._self_update_version_key('18.2.2-r7') < runtime._self_update_version_key('18.2.2-r8')
    assert runtime._self_update_version_key('18.2.2-r8') < runtime._self_update_version_key('18.2.2-r9')
    assert runtime._self_update_version_key('18.2.2-r9') < runtime._self_update_version_key('18.2.2-r10')
    assert runtime._self_update_version_key('18.2.2-r10') < runtime._self_update_version_key('18.2.3')
    # AIO Team titles are complete already; avoid appending author/date twice.
    for title, version, expected in (
        ('AIO Team (13E) IPTV 17.12.2026', '2026-12-17', 'AIO Team 13E IPTV 17.12.2026'),
        ('AIO Team (13E 19.2E) IPTV 20.12.2026', '2026-12-20', 'AIO Team 13E 19.2E IPTV 20.12.2026'),
        ('AIO Team 13E 19.2E 16E 23E IPTV 20.12.2026', '2026-12-20', 'AIO Team 13E 19.2E 16E 23E IPTV 20.12.2026'),
        ('AIO Team (13E) IPTV 17.12.2026', '2026-12-21', 'AIO Team 13E IPTV 21.12.2026'),
    ):
        result = runtime._format_repo_archive_title(title, 'AIO Team', version)
        assert result == u'📡 ' + expected
        assert runtime._extract_channel_date_key(result) == int(version.replace('-', ''))
    assert runtime.ensure_unicode(runtime._format_repo_archive_title('Polska 13E', 'M@rio', '2026-12-20')) == u'📡 Polska 13E - M@rio (2026-12-20)'

    koncior = ('Koncior 13Eipv - 2026-12-07',
               's4archive:http://example.test/Koncior.13.12.2026.zip')
    astra = ('AIO Team Astra (2026-12-08)', 'archive:https://example.test/astra.zip')
    multi = ('AIO Team Multi (2026-12-08)', 'archive:https://example.test/multi.zip')
    undated = ('Undated', 'archive:https://example.test/2026-12-29.zip')
    assert runtime._extract_channel_date_key(*koncior) == 20261207
    assert runtime._extract_channel_date_key(*undated) == 0
    assert runtime._sort_channel_lists_v12([koncior, astra, multi, undated]) == [astra, multi, koncior, undated]

    print('OK: intro handoff, asynchronous catalogue refresh, offline/invalid rows, selection and install gate')


if __name__ == '__main__':
    main()
