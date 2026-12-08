# -*- coding: utf-8 -*-
from __future__ import print_function, unicode_literals
from test_dashboard import Session, setup


def main():
    setup()
    from Plugins.SystemPlugins.PanelAIO import runtime
    from Plugins.SystemPlugins.PanelAIO.ui import modern

    session = Session()
    panel = modern.ModernPanelAIO(session, {})
    panel.image_type = 'openatv'
    calls = []
    panel._open_console_install_action = lambda title, commands: calls.append((title, commands))
    master = 'CMD:INSTALL_OSCAM_MASTER_ZEROCONF'
    ncam = 'CMD:INSTALL_NCAM_FEED'

    def rows():
        category, data = next((title, items) for title, items in panel.tabs if title == 'Softcam / OSCam')
        return dict((action, runtime.ensure_unicode(title)) for title, action in data)

    initial = rows()
    assert 'Sprawdzam feed' in initial[master]
    candidates = {
        'oscam_master_zeroconf': {'manager': 'opkg', 'package': 'enigma2-plugin-softcams-oscam-master-zeroconf',
                                  'version': '12014-git10822+foo-r3', 'display_version': '12014'},
        'ncam': {'manager': 'apt', 'package': 'enigma2-plugin-softcams-ncam',
                 'version': '1:16.2-r0', 'display_version': '16.2'},
    }
    panel._apply_optional_refresh({'softcam_feed': candidates})
    updated = rows()
    assert updated[master].endswith('12014') and 'git' not in updated[master]
    assert updated[ncam].endswith('16.2') and 'najnowszy' not in updated[ncam]
    assert 'CMD:INSTALL_BEST_OSCAM' in updated and 'CMD:INSTALL_LEVI45_OSCAM' in updated
    panel.execute_action(updated[master], master)
    panel.execute_action(updated[ncam], ncam)
    assert len(calls) == 2, calls
    assert 'enigma2-plugin-softcams-oscam-master-zeroconf=12014-git10822+foo-r3' in calls[0][1][0]
    assert calls[0][1][0].startswith('opkg install ')
    assert 'enigma2-plugin-softcams-ncam=1:16.2-r0' in calls[1][1][0]
    assert calls[1][1][0].startswith('apt-get -y install ')
    panel._apply_optional_refresh({'softcam_feed': {}})
    assert 'Brak w indeksie' in rows()[master]
    panel.execute_action(rows()[master], master)
    assert len(calls) == 2
    print('OK: Softcam / OSCam tab, dynamic release labels and exact feed package dispatch')


if __name__ == '__main__':
    main()
