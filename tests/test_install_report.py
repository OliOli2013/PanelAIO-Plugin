# -*- coding: utf-8 -*-
from __future__ import absolute_import, print_function, unicode_literals

import os
import shutil
import stat
import sys
import tempfile

from test_dashboard import Session, setup
setup()

from Plugins.SystemPlugins.PanelAIO import runtime
from Plugins.SystemPlugins.PanelAIO.core import install_report
from Plugins.SystemPlugins.PanelAIO.data.owned_projects import PROJECTS


class Panel(runtime.PanelAIO):
    lang = 'EN'
    image_type = 'openatv'
    _closed = False

    def __init__(self, path):
        self.sess = Session()
        self.path = path
        self.success_result = None

    def _get_report_output_path(self):
        return self.path

    def _show_action_result(self, result):
        self.success_result = result



def exercise(root):
    path = os.path.join(root, 'status')
    sensitive = 'https://name:secret@192.0.2.3/private?token=5678'
    with open(path, 'wb') as handle:
        handle.write(('ERROR|' + sensitive + '|download|log=/tmp/sensitive\n').encode('utf-8'))
    result = {'success': False, 'returncode': 1, 'stderr': sensitive, 'failed_command': sensitive}
    report = install_report.build(result, operation='piconupdater', status_path=path,
                                  panel_version='18.2.2-r1', image_type='openatv', lang='PL')
    assert all(value in report for value in ('PiconUpdater', 'OpenATV', '18.2.2-r1', 'Nie udało się pobrać'))
    assert all(value not in report for value in ('secret', '192.0.2.3', 'token', 'https://', '/tmp/'))
    report = install_report.build({'returncode': sensitive, 'stdout': 'No space left on device: ' + sensitive},
                                  action=sensitive, panel_version=sensitive, lang='EN')
    assert 'not enough free space' in report and sensitive not in report
    for value in (sensitive, 'download-extra'):
        with open(path, 'wb') as handle:
            handle.write(('ERROR|failed|' + value + '|log=/tmp/sensitive\n').encode('utf-8'))
        assert 'recognized reason' in install_report.build(result, status_path=path, lang='EN')

    panel = Panel(os.path.join(root, 'reports'))
    routes = dict((item[0], item) for item in PROJECTS)
    original_run = runtime.run_command_in_background
    from Plugins.SystemPlugins.PanelAIO.core import project_status
    original_program = project_status._has_program
    project_status._has_program = lambda name: name == "opkg"
    observed = []

    def fail(_session, _title, _commands, callback_on_finish=None, **_kwargs):
        observed.append(callback_on_finish)
        callback_on_finish(result)

    runtime.run_command_in_background = fail
    try:
        for repository, wanted in [('NeoRadio', 'NeoRadio'), ('PiconUpdater', 'PiconUpdater'),
                                   ('E2-Doctor-Plugin', 'E2 Doctor')]:
            _, _, title, action = routes[repository]
            if sys.version_info[0] == 2 and repository in ('PiconUpdater', 'E2-Doctor-Plugin'):
                runs = len(observed)
                runtime.PanelAIO.execute_action(panel, title, action)
                assert len(observed) == runs, 'Unsupported project must never execute'
                assert 'Python 3' in panel.sess.last[1][0]
                continue
            runtime.PanelAIO.execute_action(panel, title, action)
            assert panel.sess.last[0] is runtime.AIOInstallReportScreen, panel.sess.last
            args = panel.sess.last[1]
            report_dialog = panel.sess.last
            assert wanted in args[0] and sensitive not in args[0]
            assert not os.path.exists(panel.path), 'Viewing report must not create output'
        assert len(observed) == (3 if sys.version_info[0] == 3 else 1)
        panel.sess.last = report_dialog
        dialog = panel.sess.activate_last_dialog()
        dialog['save_actions'].actions['green']()
        filename, = os.listdir(panel.path)
        report_file = os.path.join(panel.path, filename)
        with open(report_file, 'rb') as handle:
            saved = handle.read().decode('utf-8')
        assert saved == args[0]
        assert stat.S_IMODE(os.stat(report_file).st_mode) == 0o600
        dialog['save_actions'].actions['green']()
        assert len(os.listdir(panel.path)) == 1, 'Repeated green must not create duplicates'
        success = {'success': True, 'returncode': 0}
        observed[-1](success)
        assert panel.success_result is success, 'Successful installs keep their existing behavior'
    finally:
        runtime.run_command_in_background = original_run
        project_status._has_program = original_program


if __name__ == '__main__':
    root = tempfile.mkdtemp(prefix='aio-install-report-test-')
    try:
        exercise(root)
    finally:
        shutil.rmtree(root)
    print('OK | curated report, no credential output, NeoRadio/PiconUpdater/E2 Doctor dispatch, explicit local export')
