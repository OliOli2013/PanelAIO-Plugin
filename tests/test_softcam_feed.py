# -*- coding: utf-8 -*-
from __future__ import print_function
import gzip
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import softcam_feed

MASTER = 'enigma2-plugin-softcams-oscam-master-zeroconf'
NCAM = 'enigma2-plugin-softcams-ncam'


def stanza(package, version, arch='mips32el', filename='software.ipk'):
    return ('Package: %s\nVersion: %s\nArchitecture: %s\n%s\n' %
            (package, version, arch, ('Filename: %s\n' % filename) if filename else ''))


class FeedTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.indexes = os.path.join(self.root, 'indexed')
        os.mkdir(self.indexes)
        os.mkdir(os.path.join(self.root, 'opkg'))
        self.write('opkg.conf', 'option lists_dir %s\n' % self.indexes)
        self.write('opkg/receiver.conf', 'src/gz open-feed https://example.invalid\nsrc all-feed https://example.invalid\n')
        self.called = []

    def tearDown(self):
        shutil.rmtree(self.root)

    def write(self, name, content, compressed=False):
        path = os.path.join(self.root, name)
        opener = gzip.open if compressed else open
        with opener(path, 'wb') as handle:
            handle.write(content.encode('utf-8'))

    def compare(self, version_a, version_b):
        p = subprocess.Popen(['dpkg', '--compare-versions', version_a, 'gt', version_b])
        return p.wait(), ''

    def test_opkg_only_configured_indices(self):
        self.write('indexed/open-feed',
                   stanza(MASTER, '12013-r4') + stanza(NCAM + '-dbg', '99.0') +
                   stanza(MASTER, '99999-r1', arch='aarch64') + stanza(NCAM, '55.15-r0', filename=None) +
                   stanza('oscam-master-zeroconf', '12014-r2') + stanza(NCAM, '15.9-r0; broken'),
                   compressed=True)
        self.write('indexed/all-feed',
                   stanza(MASTER, '12014-r2', arch='all') + stanza(NCAM, '15.9-r0', arch='all') +
                   stanza('ncam', '16.2-r0', arch='all'))
        # This stale index is not among configured src entries; installed-only
        # records (even when opkg list includes them) never get consulted.
        self.write('indexed/removed-feed', stanza(MASTER, '99999-r8'))
        self.write('indexed/status', stanza(NCAM, '99.99-r0'))

        def run(args):
            self.called.append(args)
            if args == ['opkg', 'print-architecture']:
                return 0, 'arch all 1\narch mips32el 10\narch aarch64 0'
            self.assertEqual(args[:2], ['opkg', 'compare-versions'])
            self.assertEqual(args[3], '>>')
            return self.compare(args[2], args[4])

        found = softcam_feed.feed_candidates(run=run, available=lambda cmd: cmd == 'opkg',
                                             config_root=self.root)
        self.assertEqual(found['oscam_master_zeroconf'], {
            'manager': 'opkg', 'package': MASTER, 'version': '12014-r2', 'display_version': '12014'})
        self.assertEqual(found['ncam'], {
            'manager': 'opkg', 'package': 'ncam', 'version': '16.2-r0', 'display_version': '16.2'})
        self.assertTrue(self.called)
        self.assertEqual(softcam_feed.feed_candidates(run=run, available=lambda cmd: cmd == 'opkg',
                                                     config_root=os.path.join(self.root, 'missing')), {})

    def test_apt_policy_and_index_must_agree(self):
        def run(args):
            if args[0:2] == ['apt-cache', 'policy']:
                return 0, (MASTER + ':\n  Candidate: 12014-r1\n' +
                           NCAM + ':\n  Candidate: 99.0\n' +
                           'ncam:\n  Candidate: 1:15.9+git-r2\n')
            if args[0:2] == ['apt-cache', 'madison']:
                return 0, ('%s | 12014-r1 | https://example.invalid Packages\n'
                           '%s | 15.12-r9 | https://example.invalid Packages\n'
                           'ncam | 1:15.9+git-r2 | https://example.invalid Packages\n'
                           'ncam-dbg | 99.5 | https://example.invalid Packages\n' % (MASTER, NCAM))
            self.fail('unexpected invocation: %r' % (args,))

        found = softcam_feed.feed_candidates(run=run, available=lambda cmd: cmd != 'opkg')
        self.assertEqual(found['oscam_master_zeroconf']['display_version'], '12014')
        self.assertEqual(found['ncam'], {
            'manager': 'apt', 'package': 'ncam', 'version': '1:15.9+git-r2', 'display_version': '15.9'})

    def test_missing_and_malformed(self):
        self.assertEqual(softcam_feed.feed_candidates(available=lambda cmd: False), {})
        self.assertIsNone(softcam_feed.feed_candidate('ncam', run=lambda args: (124, ''),
                                                      available=lambda cmd: cmd == 'opkg',
                                                      config_root=self.root))
        self.assertFalse(softcam_feed.valid_version('12014\n'))
        self.assertFalse(softcam_feed.valid_version('-r3'))


if __name__ == '__main__':
    unittest.main()
