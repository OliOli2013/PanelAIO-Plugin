# -*- coding: utf-8 -*-
from __future__ import print_function
from test_dashboard import Geometry, Session, setup
from xml.etree import ElementTree as ET


def test_intro(runtime, modern, main):
    from Plugins.SystemPlugins.PanelAIO.ui import startup
    session = Session()
    setting = startup.startup_intro_setting()
    original_asset = startup._ART
    payload = {'repo_lists': [], 's4a_lists_full': []}

    def open_start():
        main.open_main(session)
        assert session.last[0] is modern.ModernLoadingScreen
        callback = session.callback
        loading = session.activate_last_dialog()
        return loading, callback

    try:
        for dims in ((720, 576), (1280, 720), (1920, 1080), (3840, 2160)):
            Geometry.dims = dims
            loading, callback = open_start()
            skin = ET.fromstring(loading.skin)
            assert skin.get('size') == '%d,%d' % dims and skin.get('flags') == 'wfNoBorder'
            assert loading['brand'].instance.path.endswith('aio_panel.png')
            assert not loading['fallback'].visible and not loading['message'].visible
            assert loading['progress'].value_range == (0, 100)
            loading._open_panel_safe(payload)
            assert not hasattr(loading, 'result')
            timer = loading._timer
            tick = timer.callback[0]
            for i in range(29):
                tick()
                assert not hasattr(loading, 'result')
            assert loading['progress'].value == 96
            tick()
            assert loading['progress'].value == 100 and not timer.active()
            assert loading.result == (payload,)
            callback(*loading.result)
            assert session.last[:2] == (modern.ModernPanelAIO, (payload,))

        waiting, callback = open_start()
        waiting['intro_actions'].actions['ok']()
        assert waiting['message'].visible and not waiting['brand'].visible
        assert not hasattr(waiting, 'result')
        waiting._open_panel_safe(payload)
        callback(*waiting.result)
        assert session.last[:2] == (modern.ModernPanelAIO, (payload,))

        aborted, callback = open_start()
        aborted['intro_actions'].actions['cancel']()
        aborted._open_panel_safe(payload)
        assert aborted.result == (None,)
        callback(*aborted.result)
        assert session.last[0] is modern.ModernLoadingScreen

        startup._ART = '/missing-aio-panel-title.png'
        missing, callback = open_start()
        assert missing['fallback'].visible and missing._timer is not None
        missing._open_panel_safe(payload)
        missing['intro_actions'].actions['ok']()
        assert missing.result == (payload,)

        setting.value = False
        disabled, callback = open_start()
        assert disabled._timer is None and not disabled._intro_active
        assert ET.fromstring(disabled.skin).find("widget[@name='brand']") is None
        disabled._open_panel_safe(payload)
        assert disabled.result == (payload,)
    finally:
        startup._ART = original_asset
        setting.value = True
        Geometry.dims = (1280, 720)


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


def main():
    setup()
    from Plugins.SystemPlugins.PanelAIO import runtime
    from Plugins.SystemPlugins.PanelAIO.ui import modern, main as panel_entry
    test_intro(runtime, modern, panel_entry)
    test_card(runtime, modern)
    assert runtime._self_update_version_key('18.2.1') < runtime._self_update_version_key('18.2.2~rc1')
    assert runtime._self_update_version_key('18.2.2~rc1') < runtime._self_update_version_key('18.2.2')
    assert runtime._self_update_version_key('18.2.2') < runtime._self_update_version_key('18.2.2-r1')
    assert runtime._self_update_version_key('18.2.2-r1') < runtime._self_update_version_key('18.2.2-r2')
    assert runtime._self_update_version_key('18.2.2-r2') < runtime._self_update_version_key('18.2.2-r3')
    assert runtime._self_update_version_key('18.2.2-r3') < runtime._self_update_version_key('18.2.2-r4')
    koncior = ('Koncior 13Eipv - 2026-12-07',
               's4archive:http://example.test/Koncior.13.12.2026.zip')
    astra = ('AIO Team Astra (2026-12-08)', 'archive:https://example.test/astra.zip')
    multi = ('AIO Team Multi (2026-12-08)', 'archive:https://example.test/multi.zip')
    undated = ('Undated', 'archive:https://example.test/2026-12-29.zip')
    assert runtime._extract_channel_date_key(*koncior) == 20261207
    assert runtime._extract_channel_date_key(*undated) == 0
    assert runtime._sort_channel_lists_v12([koncior, astra, multi, undated]) == [astra, multi, koncior, undated]

    print('OK: full-screen title, background load gate, 30 timer ticks, skip, exit, disable, fallback and project INFO')


if __name__ == '__main__':
    main()
