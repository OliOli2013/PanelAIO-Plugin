# -*- coding: utf-8 -*-
from __future__ import print_function
from test_dashboard import Geometry, Session, setup
from xml.etree import ElementTree as ET


def test_intro(runtime, modern, main):
    session = Session()
    class TimedCall(object):
        def __init__(self, func, args):
            self.pending = True
            self.func, self.args = func, args
        def active(self):
            return self.pending
        def cancel(self):
            self.pending = False
        def fire(self):
            assert self.pending
            self.cancel()
            self.func(*self.args)

    old_clock, old_later = modern._intro_clock, runtime.reactor.callLater
    now = [100.0]
    modern._intro_clock = lambda: now[0]
    runtime.reactor.callLater = lambda delay, f, *args: TimedCall(f, args)
    try:
        for dims in ((720, 576), (1280, 720), (1920, 1080)):
            Geometry.dims = dims
            main.open_main(session)
            assert session.last[0] is modern.ModernLoadingScreen
            loading = session.activate_last_dialog()
            skin = ET.fromstring(loading.skin)
            assert skin.find("widget[@name='intro']") is not None
            assert loading._intro_running and loading._intro_timer.active()
            file0 = loading['intro'].instance.path
            assert file0.endswith('signal_00.png')
            data = {'repo_lists': [], 's4a_lists_full': []}
            loading._open_panel_safe(data)
            assert loading._intro_finish_call.active() and not hasattr(loading, 'result')
            for index in range(1, 8):
                now[0] += 0.075
                loading._intro_timer.fire()
                assert loading['intro'].instance.path.endswith('signal_%02d.png' % index)
            waiting = loading._intro_timer
            now[0] += 0.4
            loading._intro_finish_call.fire()
            assert loading.result == (data,)
            assert not waiting.active() and not loading._intro_running
            phase = loading._intro_phase
            loading._animate_intro()
            assert loading._intro_phase == phase
            loading._open_panel_safe({'unexpected': True})
            assert loading.result == (data,)
            session.callback(*loading.result)
            assert session.last[:2] == (modern.ModernPanelAIO, (data,))
        original_frames = modern._INTRO_FRAMES
        try:
            modern._INTRO_FRAMES = ('/missing-intro.png',)
            main.open_main(session)
            loading = session.activate_last_dialog()
            loading._open_panel_safe({})
            assert not loading._intro_running and hasattr(loading, 'result')
        finally:
            modern._INTRO_FRAMES = original_frames
    finally:
        Geometry.dims = (1280, 720)
        modern._intro_clock, runtime.reactor.callLater = old_clock, old_later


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
    print('OK: PNG intro frames, fast-start visibility, missing asset fallback, cancellation, project INFO, RC upgrade ordering')


if __name__ == '__main__':
    main()
