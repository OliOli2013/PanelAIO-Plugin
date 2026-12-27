# -*- coding: utf-8 -*-
"""Offline tests for repeat updates of both OSCam service table formats."""
from __future__ import unicode_literals

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import oscam_data


SOURCE = ('ABCD:72|Provider|Alpha\n'
          '1234:21|Other|In between\n'
          'ABCD:72|Provider|Beta\n')


class ServiceMergeTests(unittest.TestCase):
    def test_repeat_install(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        path = os.path.join(root, 'source')
        prepared = os.path.join(root, 'prepared')
        target = os.path.join(root, 'target')
        os.mkdir(prepared)
        os.mkdir(target)
        with open(path, 'wb') as stream:
            stream.write(SOURCE.encode('utf-8'))
        data = oscam_data.prepare('services', path, prepared)
        first = oscam_data.install('services', prepared, [target])
        self.assertEqual(first['changed'], 2)
        second = oscam_data.install('services', prepared, [target])
        self.assertEqual((second['changed'], second['unchanged']), (0, 2))
        self.assertEqual(second['backups'], [])
        for name in ('oscam.srvid', 'oscam.srvid2'):
            with open(os.path.join(target, name), 'rb') as stream:
                self.assertEqual(stream.read(), data[name].encode('utf-8'))

    def test_add_and_replace_conflicting_records(self):
        local = '# Local\n; comment\n1111:2222|P|Local||\n'
        tables, count = oscam_data.service_data(SOURCE)
        self.assertEqual(count, 3)
        for text in tables.values():
            rows = text.splitlines()
            key = rows[0].split('|')[0].lower()
            incoming = text.encode('utf-8')
            for existing in (0, 1, 2, 3):
                old = (local + (key + '|P|Stale||\n') * existing).encode('utf-8')
                merged = oscam_data.merge_services(old, incoming)
                self.assertTrue(merged.startswith(local.encode('utf-8')))
                updated = merged.decode('utf-8')[len(local):].splitlines()
                extra = [key + '|P|Stale||'] if existing == 3 else []
                self.assertEqual(sorted(updated), sorted(rows + extra))
                self.assertLess(updated.index(rows[0]), updated.index(rows[2]))
                self.assertEqual(oscam_data.merge_services(merged, incoming), merged)

    def test_offline_softcam_file(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        path = os.path.join(root, 'sample')
        target = os.path.join(root, 'target')
        os.mkdir(target)
        # Fictitious format-only fixture. No remote data, no actual credentials.
        sample = b'A 0000 00 0000\n'
        with open(path, 'wb') as stream:
            stream.write(sample)
        oscam_data.prepare('softcamkey', path, root)
        first = oscam_data.install('softcamkey', root, [target])
        self.assertEqual(first['changed'], 1)
        self.assertEqual(oscam_data.install('softcamkey', root, [target])['unchanged'], 1)
        with open(path, 'wb') as stream:
            stream.write(b'<html>unavailable</html>')
        self.assertRaises(ValueError, oscam_data.prepare, 'softcamkey', path, root)
        with open(os.path.join(target, 'SoftCam.Key'), 'rb') as stream:
            self.assertEqual(stream.read(), sample)

    def test_reject_incomplete_source(self):
        for text in ('# only a comment', SOURCE + 'broken', SOURCE + 'ABCD:72|P|'):
            self.assertRaises(ValueError, oscam_data.service_data, text)


if __name__ == '__main__':
    unittest.main()
