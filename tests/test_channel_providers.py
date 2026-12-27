# -*- coding: utf-8 -*-
"""Exercise both catalogue actions offline, without installing on a receiver."""
from __future__ import print_function, unicode_literals

import sys
import types
from test_dashboard import Session, setup
setup()
from Plugins.SystemPlugins.PanelAIO import runtime
from Plugins.SystemPlugins.PanelAIO.core import action_registry, channel_providers as providers
from Plugins.SystemPlugins.PanelAIO.ui import modern


def example(variant, day):
    name = 'ciefp-E2-%s-%s.zip' % (variant, day)
    return dict(name=name, type='file', download_url='https://raw.githubusercontent.com/' +
                providers.CIEFP_REPO + '/master/' + name)


def test_choices():
    old = example('2satA-19E-13E', '31.12.2025')
    new = example('2satA-19E-13E', '01.01.2026')
    multi = example('10sat-39E-28E-23E-19E-16E-13E-9E-4.8E-1.9E-0.8W', '29.11.2026')
    motor = example('75E-34W', '29.11.2026')
    bad = [None, {}, dict(new, type='dir'), dict(new, name=13),
           dict(new, download_url='https://example.org/' + new['name']),
           dict(new, download_url=new['download_url'] + '?b=1'),
           example('../19E', '31.12.2026'), example('1sat-19E', '31.02.2026')]
    assert not providers.ciefp_choices(bad)
    assert not providers.ciefp_choices({'message': 'rate limit'})
    rows = providers.ciefp_choices([motor, multi, new, old] + bad)
    assert [row[1] for row in rows] == [x['download_url'] for x in (new, multi, motor)]
    return [old, new]


def test_titles():
    fmt = runtime._format_repo_archive_title
    date = '2026-12-26'
    for pos in ('13E', '13E 19.2E', '13E 19.2E 16E 23E'):
        base = 'AIO Team ' + pos + ' IPTV'
        expected = '📡 ' + base + ' - (' + date + ')'
        for title, author in [(base, ''), (base, 'AIO Team'),
                              ('AIO Team (' + pos + ') IPTV 20.12.2026', 'AIO Team'),
                              ('Polska ' + pos + ' IPTV', 'AIO Team')]:
            assert fmt(title, author, date) == expected
            assert runtime._extract_channel_date_key(expected) == 20261226
    assert fmt('Polska 13E', 'M@rio', date) == '📡 Polska 13E - M@rio (2026-12-26)'


def test_progress():
    class RunNow(object):
        def __init__(self, target):
            self.start = target

    class Refused(RunNow):
        def __init__(self, target):
            raise RuntimeError('No thread available')

    session = Session()
    screens, messages = [], []
    def opened(cls, *args, **kw):
        assert cls is runtime.AIOOperationProgress
        dialog = cls(session, *args, **kw)
        screens.append(dialog)
        return dialog

    session.open = opened
    runtime.show_message_compat = lambda ses, msg, *a, **kw: messages.append(msg)
    runtime.reactor.callLater = lambda delay, fn: fn()
    runtime._operation_language = lambda s: 'PL'
    for worker, ok in ((RunNow, True), (RunNow, False), (Refused, False)):
        runtime.Thread = worker
        def run(*a, **kw):
            assert not hasattr(screens[-1], 'result')
            return dict(success=ok, returncode=0 if ok else 1, stderr='')
        runtime._run_commands_safe = run
        runtime.run_command_in_background(session, 'Test', [])
        assert 'Trwa wykonywanie' in screens[-1]['message'].getText()
        assert hasattr(screens[-1], 'result')
        assert messages[-1].startswith('Zakończono:' if ok else 'Operacja nie powiodła się:')
    assert len(screens) == len(messages) == 3


def test_ui(catalogue):
    session = Session()
    panel = modern.ModernPanelAIO(session, {'repo_lists': [], 's4a_lists_full': [],
                                            'channel_status': {}, 'channel_loading': True})
    for lang in ('PL', 'EN'):
        panel.set_language(lang)
        for loading in (True, False):
            panel.fetched_data_cache['channel_loading'] = loading
            panel.set_language(lang)
            items = panel.tabs[0][1]
            assert [a for n, a in items[-2:]] == ['CMD:LIST_VHANNIBAL', 'CMD:LIST_CIEFP']
            assert 'CMD:UPDATE_SATELLITES_XML' in [a for n, a in items[:-2]]
            assert all(not action_registry.requires_confirmation(a) for n, a in items[-2:])
    assert not runtime._prepare_channel_lists_v1201(
        [('Vhanibal', 'archive:https://example.org/x.zip'),
         ('Ciefp', 'archive:https://example.org/y.zip')], [])
    seen, jobs = [], []

    class Official(object):
        name = 'Vhannibal AutoSetting 1.0'
        def __call__(self, session):
            seen.append(session)

    registry = types.ModuleType('Components.PluginComponent')
    registry.plugins = registry
    sys.modules[registry.__name__] = registry
    runtime.PluginDescriptor.WHERE_PLUGINMENU = 1
    registry.getPlugins = lambda where: [Official()]
    panel.execute_action(*items[-2])
    assert seen == [session]
    registry.getPlugins = lambda where: []
    runtime.show_message_compat = lambda ses, msg, *a, **kw: seen.append(msg)
    panel.execute_action(*items[-2])
    assert (providers.VHANNIBAL_SITE in str(seen[-1]) or
            session.last[2].get('qr_url') == providers.VHANNIBAL_SITE)

    class Worker(object):
        def __init__(self, target):
            self.start = lambda: jobs.append(target)

    runtime.Thread = Worker
    panel['update_status'].setText('AIO update available')
    runtime._fetch_json_url = lambda url, **kw: catalogue if url == providers.CIEFP_API else []
    panel.execute_action(*items[-1])
    panel.execute_action(*items[-1])
    assert len(jobs) == 1
    jobs.pop()()
    assert panel['update_status'].getText() == 'AIO update available'
    choose = session.callback
    rows = session.last[2]['list']
    assert len(rows) == 1 and rows[0][1] == catalogue[-1]['download_url']
    choose(None)
    assert session.callback is choose
    choose(rows[0])
    options = session.last[2]['list']
    assert [x[1] for x in options] == ['preserve', 'replace', 'cancel']
    session.callback(options[-1])
    runtime._fetch_json_url = lambda *a, **kw: None
    panel.open_ciefp()
    jobs.pop()()
    assert 'unavailable' in seen[-1]
    panel.open_ciefp()
    before = len(seen)
    panel._closed = True
    jobs.pop()()
    assert len(seen) == before
    del panel['function_description']
    runtime.PanelAIO.update_function_description(panel)


if __name__ == '__main__':
    test_titles()
    test_ui(test_choices())
    test_progress()
    print('OK | channel titles, provider order PL/EN, Vhannibal, Ciefp, cancel, offline and close')
