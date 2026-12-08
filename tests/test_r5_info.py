# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals

from test_dashboard import Session, setup
from xml.etree import ElementTree


def main():
    setup()
    from Plugins.SystemPlugins.PanelAIO import runtime
    from Plugins.SystemPlugins.PanelAIO.core import channel_info
    from Plugins.SystemPlugins.PanelAIO.ui import modern

    url = 'https://example.test/Polska.13E.19E.zip'
    action = 'archive:' + url
    title = 'Polska 13E 19.2E 16E 23E AIO Panel - AIO Team (2026-12-08)'
    name = 'Polska 13E 19.2E 16E 23E AIO Panel z pełną nazwą wydania'
    notes = 'Aktualizacja 08.12.2026: Astra 19,2°E, aktualizacja DVB 16 usług.'
    channel_info.register(title, action, name, 'AIO Team', '2026-12-08', notes, source='PanelAIO-Lists')

    # An old visible row and the refreshed row can share the literal ZIP URL.
    new_title = title.replace('2026-12-08', '2026-12-09')
    channel_info.register(new_title, action, name, 'AIO Team', '2026-12-09',
                          'Aktualizacja 08.12.2026: stare zmiany.')
    new_details = channel_info.details(new_title, action)
    assert '09.12.2026' in new_details and 'stare zmiany' not in new_details
    assert 'Brak opisu zmian dla tej daty' in new_details
    unknown = channel_info.details('Zewnętrzna lista', action, 'EN')
    assert unknown.startswith('Zewnętrzna lista\n')
    assert 'Not listed in the catalogue' in unknown and '2026' not in unknown

    # Activate the real INFO entry point using the Enigma2 test doubles.
    session = Session()
    panel = modern.ModernPanelAIO(session, {
        'repo_lists': [(title, action)],
        's4a_lists_full': [],
        'channel_status': {action: 'unavailable'},
    })
    for callback in panel.onLayoutFinish:
        callback()
    target = next((ti, ri) for ti, (_, rows) in enumerate(panel.tabs)
                  for ri, (_, a) in enumerate(rows) if a == action)
    panel.switch_tab(target[0])
    panel['menu'].moveToIndex(target[1])
    panel._focus = 'menu'
    panel.open_support()
    assert session.last[0] is runtime.AIOTextViewerScreen
    card = session.activate_last_dialog()
    content = runtime.ensure_unicode(card['text'].getText())
    assert content.startswith(name + '\n')
    for fact in ('Autor: AIO Team', 'Data wydania: 08.12.2026', notes, 'Źródło chwilowo niedostępne'):
        assert fact in content, (fact, content)
    assert ElementTree.fromstring(card.skin).find("widget[@name='text']") is not None
    assert 'Archive verified' in channel_info.details(title, action, 'EN', 'available')
    assert channel_info.status_label('invalid') == 'Archiwum nie przeszło sprawdzenia'
    print('OK: channel INFO, full title, release-bound offline notes, statuses, PL/EN and fallback')


if __name__ == '__main__':
    main()
