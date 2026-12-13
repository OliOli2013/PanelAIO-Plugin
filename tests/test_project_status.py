# -*- coding: utf-8 -*-
from __future__ import absolute_import, print_function, unicode_literals

import io
import json
import os
import shutil
import sys
import tempfile
import unittest

from test_dashboard import setup

setup()
from Plugins.SystemPlugins.PanelAIO.core import project_status as status
from Plugins.SystemPlugins.PanelAIO.data.owned_projects import PROJECTS


class ProjectStatusTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='aio-project-status-')
        os.mkdir(os.path.join(self.root, 'Extensions'))

    def tearDown(self):
        shutil.rmtree(self.root)

    def put(self, folder, name, content=''):
        directory = os.path.join(self.root, 'Extensions', folder)
        if not os.path.isdir(directory):
            os.mkdir(directory)
        with io.open(os.path.join(directory, name), 'w', encoding='utf-8') as handle:
            handle.write(content)

    def collect(self, action, fetch, major=3, managers=('opkg',)):
        return status.collect_project_status(action, root=self.root, python_major=major,
                                             has_program=lambda name: name in managers, fetch=fetch)

    def test_exact_actions_and_unknown_projects(self):
        scoped = [row for row in PROJECTS if status.project_for_action(row[3])]
        self.assertEqual(set(row[0] for row in scoped), set(('E2-Doctor-Plugin', 'NeoRadio', 'PiconUpdater')))
        self.assertIsNone(status.project_for_action('https://github.com/OliOli2013/NeoRadio'))
        self.assertIsNone(status.project_for_action('remote_script:https://example.invalid/E2-Doctor-Plugin/main/installer.sh'))
        self.assertEqual(status.status_summary(None), '')

    def test_local_and_remote_failures_stay_distinct(self):
        def offline(url, limit):
            raise IOError('no network')
        row = self.collect('NeoRadio', offline)
        self.assertEqual(row['state'], 'not_installed')
        self.assertIsNone(row['available'])
        self.assertIn('Nie można potwierdzić dostępnej wersji.', status.status_details(row))
        self.put('NeoRadio', 'plugin.py')
        row = self.collect('NeoRadio', offline)
        self.assertEqual(row['state'], 'installed')
        self.assertIsNone(row['installed'])
        self.assertIn('The plugin is installed, but its version could not be read.', status.status_details(row, 'EN'))
        row = status.local_project_status('PiconUpdater', root=os.path.join(self.root, 'missing'), python_major=3)
        self.assertEqual(row['state'], 'unknown')
        self.assertFalse(row['checked_remote'])

    def test_neoradio_uses_verified_release_asset_and_version_matched_notes(self):
        self.put('NeoRadio', 'plugin.py', 'PLUGIN_VERSION = "3.2.0"\n')
        calls = []
        def fetch(url, limit):
            calls.append(url)
            if url.endswith('/releases/latest'):
                return json.dumps({'tag_name': 'v3.2.1', 'draft': False, 'prerelease': False, 'body': '',
                                   'assets': [{'name': 'enigma2-plugin-extensions-neoradio_all.ipk'}]})
            return '# NeoRadio 3.2.1\n\n- Lepszy widok Retro.\n- Nowy ekran Future.'
        row = self.collect('NeoRadio', fetch)
        self.assertEqual(row['state'], 'update')
        self.assertEqual((row['installed'], row['available']), ('3.2.0', '3.2.1'))
        self.assertEqual(row['notes'], ['Lepszy widok Retro.', 'Nowy ekran Future.'])
        self.assertTrue(calls[0].startswith('https://api.github.com/repos/OliOli2013/NeoRadio/'))
        self.assertTrue(calls[1].endswith('/main/CHANGELOG_3_2_1.md'))
        row = self.collect('NeoRadio', lambda u, n: json.dumps({'tag_name': 'v3.2.1', 'assets': [{'name': 'unrelated.ipk'}]}))
        self.assertEqual(row['state'], 'installed')
        self.assertIsNone(row['available'])

    def test_picon_package_version_not_asset_tag_and_python_requirement(self):
        self.put('PiconUpdater', 'plugin.py')
        self.put('PiconUpdater', 'version', '2.0.1\n')
        calls = []
        def fetch(url, limit):
            calls.append(url)
            if url.endswith('/version'):
                return '2.0.1\n'
            return 'PiconUpdater 2.0.1\n- Nowy wybór satelity.\n\nPiconUpdater 2.0.0\n- Not this version.'
        row = self.collect('PiconUpdater', fetch)
        self.assertEqual(row['state'], 'installed')
        self.assertEqual(row['available'], '2.0.1')
        self.assertEqual(row['notes'], ['Nowy wybór satelity.'])
        self.assertTrue(all('releases' not in url for url in calls))
        row = self.collect('PiconUpdater', fetch, major=2)
        self.assertEqual((row['state'], row['reason']), ('incompatible', 'python3'))

    def test_e2doctor_reads_manifest_and_distinguishes_opkg(self):
        self.put('E2Doctor', 'plugin.py', 'PLUGIN_VERSION = "1.0.0"\n')
        self.put('E2Doctor', '__init__.py', 'PLUGIN_VERSION = "2.3.0"\n')
        manifest = {
            'version': '3.0.0', 'min_python': 3, 'notes': ['Poprawiono skanowanie.'], 'notes_en': ['Improved background scanning.'],
            'download_url': 'https://raw.githubusercontent.com/OliOli2013/E2-Doctor-Plugin/main/releases/enigma2-plugin-extensions-e2doctor_3.0.0_all.ipk'}
        row = self.collect('E2-Doctor-Plugin', lambda u, n: json.dumps(manifest), managers=('dpkg',))
        self.assertEqual((row['state'], row['reason']), ('update', ''))
        self.assertEqual(row['available'], '3.0.0')
        missing = self.collect('E2-Doctor-Plugin', lambda u, n: json.dumps(manifest), managers=())
        self.assertEqual((missing['state'], missing['reason']), ('incompatible', 'package_manager'))
        self.assertEqual(row['installed'], '2.3.0')
        self.assertIn('Improved background scanning.', status.status_details(row, 'EN'))
        row = self.collect('E2-Doctor-Plugin', lambda u, n: json.dumps(manifest))
        self.assertEqual(row['state'], 'update')
        manifest['download_url'] = 'https://example.invalid/redirection'
        row = self.collect('E2-Doctor-Plugin', lambda u, n: json.dumps(manifest))
        self.assertIsNone(row['available'])

    def test_incomplete_or_unverified_versions_are_not_updates(self):
        self.put('NeoRadio', 'plugin.pyc')
        row = self.collect('NeoRadio', lambda u, n: json.dumps({
            'tag_name': 'v3.2.1', 'body': 'Notes for version 3.2.1',
            'assets': [{'name': 'enigma2-plugin-extensions-neoradio_all.ipk'}]}))
        self.assertTrue(row['present'])
        self.assertIsNone(row['installed'])
        self.assertEqual(row['state'], 'installed')
        self.assertEqual(row['available'], '3.2.1')


if __name__ == '__main__':
    unittest.main()
