# -*- coding: utf-8 -*-
from __future__ import print_function
from test_dashboard import Geometry, Session, setup
from xml.etree import ElementTree as ET


def test_intro(runtime, modern, main):
    session = Session()
    for dims in ((720, 576), (1280, 720), (1920, 1080)):
        Geometry.dims = dims
        main.open_main(session)
        assert session.last[0] is modern.ModernLoadingScreen
        loading = session.activate_last_dialog()
        skin = ET.fromstring(loading.skin)
        assert len([n for n in skin if n.get('name', '').startswith('light')]) == modern._INTRO_STEPS
        assert loading._intro_running and loading._intro_timer.active()
        initial_pos = loading['logo'].instance.position.coords
        for _ in range(7):
            loading._intro_timer.cancel()
            loading._animate_intro()
        assert loading['logo'].instance.position.coords != initial_pos
        values = {loading['light%d' % i].instance.background for i in range(modern._INTRO_STEPS)}
        assert len(values) >= 3, values
        waiting = loading._intro_timer
        data = {'repo_lists': [], 's4a_lists_full': []}
        loading._open_panel_safe(data)
        assert loading.result == (data,)
        assert not waiting.active() and not loading._intro_running
        phase = loading._intro_phase
        loading._animate_intro()
        assert loading._intro_phase == phase
        loading._open_panel_safe({'unexpected': True})
        assert loading.result == (data,)
        session.callback(*loading.result)
        assert session.last[:2] == (modern.ModernPanelAIO, (data,))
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
    print('OK: animated Enigma2 entry, cancellation, project INFO, RC upgrade ordering')


if __name__ == '__main__':
    main()
