# -*- coding: utf-8 -*-
"""Exercise branch/update/rollback control flow with simulated package managers.

Only a private copy of installer.sh runs. Network and package writes are stubbed.
"""
from __future__ import absolute_import, print_function, unicode_literals

import io
import os
import shutil
import shlex
import stat
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREVIOUS = '18.2.1'
STABLE = '18.2.4'
BETA = '18.2.2-r10'
PIN = '16f348418de708cfca03b19b6f5f575ebe2f06f5'

HELPER = '''aio_acquire_lock() { AIO_LOCK_DIR="$1"; printf 'lock %s\\n' "$1" >> "$TRACE"; }
aio_release_lock() { printf 'unlock %s\\n' "$AIO_LOCK_DIR" >> "$TRACE"; }
aio_secure_download() { "$BIN/provider" "$1" "$2"; }
aio_sha256() { printf '%064d\\n' 0; }
aio_python() { command -v python3; }
aio_free_kb() { printf '16000\\n'; }
aio_package_is_configured() { [ "$1" = 'install ok installed' ]; }
'''
PROVIDER = '''#!/bin/sh
printf 'get %s\\n' "$1" >> "$TRACE"
case "$1" in
    https://raw.githubusercontent.com/OliOli2013/PanelAIO-Plugin/*) ;;
    https://github.com/OliOli2013/PanelAIO-Plugin/releases/download/*) printf 'verified fallback' > "$2"; exit 0 ;;
    *) exit 91 ;;
esac
case "$1" in
    */aio_safe_common.sh) cp "$FIXTURES/helper.sh" "$2" ;;
    */version.txt) printf '%s\\n' "$TARGET_VERSION" > "$2" ;;
    */SHA256SUMS.txt)
        printf '%s  release/enigma2-plugin-extensions-panelaio_%s_all.%s\\n' "$FAKE_HASH" "$TARGET_VERSION" "$FORMAT" > "$2" ;;
    */core/ipk_validator.py) cp "$FIXTURES/validator.py" "$2" ;;
    */release/*) [ "$NO_PACKAGE" = 0 ] || exit 92; printf 'package fixture' > "$2" ;;
    *) exit 93 ;;
esac
'''
WGET = '''#!/bin/sh
while [ "$#" -gt 0 ]; do
    case "$1" in
        -O) OUT="$2"; shift ;;
        https://*) exec "$BIN/provider" "$1" "$OUT" ;;
    esac
    shift
done
exit 1
'''
OPKG = '''#!/bin/sh
printf 'opkg %s\\n' "$*" >> "$TRACE"
case "$1" in
    list-installed) printf 'enigma2-plugin-extensions-panelaio - %s\\n' "$(cat "$DB")" ;;
    status) printf 'Status: install ok installed\\n' ;;
    compare-versions) { [ "$2" = 18.2.4 ] || [ "$2" = 18.2.2-r10 ]; } && [ "$4" = 18.2.1 ] ;;
    --force-downgrade|--force-reinstall)
        printf '%s\\n' "$TARGET_VERSION" > "$DB"
        [ "$NO_VERIFY" = 1 ] || printf '%s\\n' "$TARGET_VERSION" > "$DST/version.txt" ;;
    *) exit 90 ;;
esac
'''
DPKG = '''#!/bin/sh
printf 'dpkg %s\\n' "$*" >> "$TRACE"
case "$1" in
    --compare-versions) { [ "$2" = 18.2.4 ] || [ "$2" = 18.2.2-r10 ]; } && [ "$4" = 18.2.1 ] ;;
    --force-downgrade|-i)
        printf '%s\\n' "$TARGET_VERSION" > "$DB"
        [ "$NO_VERIFY" = 1 ] || printf '%s\\n' "$TARGET_VERSION" > "$DST/version.txt" ;;
    *) exit 90 ;;
esac
'''
DPKG_QUERY = '''#!/bin/sh
case "$2" in
    *Version*) cat "$DB" ;;
    *Status*) printf 'install ok installed\\n' ;;
    *) exit 90 ;;
esac
'''


def write(path, content, executable=False):
    with io.open(path, 'w', encoding='utf-8') as handle:
        handle.write(content)
    if executable:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)


def shell_case(root, scenario, branch, before, target, manager='opkg',
               bad_hash=False, unavailable=False, bad_after=False, before_disk=None):
    private = os.path.join(root, scenario)
    fixtures = os.path.join(private, 'fixtures')
    bin_dir = os.path.join(private, 'bin')
    dst = os.path.join(private, 'installed')
    trace = os.path.join(private, 'trace')
    db = os.path.join(private, 'package_db')
    for directory in (fixtures, bin_dir, os.path.join(dst, 'core')):
        os.makedirs(directory)
    with io.open(os.path.join(ROOT, 'installer.sh'), encoding='utf-8') as handle:
        script = handle.read().replace('DST=\'/usr/lib/enigma2/python/Plugins/SystemPlugins/PanelAIO\'',
                                       'DST=\'%s\'' % dst)
    script = script.replace("LOG='/tmp/aio_github_update.log'", "LOG='%s'" % os.path.join(private, 'update.log'))
    script = script.replace('for ROOT in /tmp /media/hdd /media/usb; do', "for ROOT in '%s'; do" % private)
    script = script.replace('if [ "$ROOT" != /tmp ]; then', 'if false; then')
    path = os.path.join(private, 'installer.sh')
    write(path, script)
    write(os.path.join(fixtures, 'helper.sh'), HELPER)
    write(os.path.join(fixtures, 'validator.py'),
          'from __future__ import print_function\nimport os\nprint("OK|enigma2-plugin-extensions-panelaio|%s|all" % os.environ["TARGET_VERSION"])\n')
    write(os.path.join(dst, 'version.txt'), (before if before_disk is None else before_disk) + '\n')
    write(os.path.join(dst, 'core', 'selftest.py'), 'pass\n')
    write(db, before + '\n')
    for tool in ('awk', 'df', 'mktemp', 'rm', 'tee', 'mv', 'mkdir', 'tr', 'grep', 'dirname', 'cat', 'cp', 'python3'):
        source = '/usr/bin/' + tool
        if not os.path.exists(source):
            source = '/bin/' + tool
        os.symlink(source, os.path.join(bin_dir, tool))
    for tool, code in [('wget', WGET), ('provider', PROVIDER)] + (
            [('opkg', OPKG)] if manager == 'opkg' else [('apt-get', '#!/bin/sh\nexit 0\n'), ('dpkg', DPKG), ('dpkg-query', DPKG_QUERY)]):
        write(os.path.join(bin_dir, tool), code, executable=True)
    env = dict(os.environ, PATH=bin_dir, TRACE=trace, BIN=bin_dir, FIXTURES=fixtures, DST=dst, DB=db,
               TARGET_VERSION=target, FAKE_HASH=('1' if bad_hash else '0') + '0' * 63,
               FORMAT=('ipk' if manager == 'opkg' else 'deb'),
               NO_PACKAGE='1' if unavailable else '0', NO_VERIFY='1' if bad_after else '0')
    proc = subprocess.Popen(['/bin/sh', path, branch], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    output = proc.communicate()[0].decode('utf-8')
    with io.open(trace, encoding='utf-8') as handle:
        events = handle.read()
    return proc.returncode, output, events


def exercise_shell(root):
    for manager in ('opkg', 'dpkg'):
        for index, before in enumerate((PREVIOUS, BETA, '18.2.3')):
            code, out, events = shell_case(root, 'stable-upgrade-%s-%s' % (manager, index),
                                            'main', before, STABLE, manager)
            assert code == 0 and 'Verified version ' + STABLE in out, out
            assert '/main/version.txt' in events and '--force-downgrade' not in events, events
        for bad in (False, True):
            code, out, events = shell_case(root, 'fallback-%s-%s' % (manager, bad), 'main', '18.2.3', STABLE, manager, unavailable=True, bad_hash=bad)
            assert '/releases/download/' + STABLE in events, events
            if bad:
                assert code != 0 and 'Checksum mismatch' in out and ' --force-' not in events, out
            else:
                assert code == 0 and 'Verified version ' + STABLE in out, out
        code, out, events = shell_case(root, 'rollback-' + manager, 'rollback', STABLE, PREVIOUS, manager)
        assert code == 0 and 'Verified version ' + PREVIOUS in out, out
        assert ('/' + PIN + '/version.txt') in events and ('/' + PIN + '/SHA256SUMS.txt') in events, events
        assert manager + ' --force-downgrade ' in events and '--force-reinstall' not in events, events
        assert events.index('lock opkg') < events.index(manager + ' --force-downgrade '), events
        assert 'unlock opkg' in events and 'unlock plugin_update' in events, events

    code, out, events = shell_case(root, 'test-update', 'test', PREVIOUS, BETA)
    assert code == 0 and 'Verified version ' + BETA in out, out
    assert '/test/version.txt' in events and 'opkg --force-reinstall install ' in events
    assert '--force-downgrade' not in events
    code, out, events = shell_case(root, 'normal-downgrade', 'main', STABLE, PREVIOUS)
    assert code != 0 and 'Installed package is newer' in out and ' --force-' not in events, (out, events)
    for name, branch, before, target, kwargs, expected in (
            ('wrong-current', 'rollback', BETA, PREVIOUS, {}, 'only allowed'),
            ('wrong-files', 'rollback', STABLE, PREVIOUS, {'before_disk': BETA}, 'only allowed'),
            ('wrong-target', 'rollback', STABLE, STABLE, {}, 'Unexpected rollback target'),
            ('wrong-hash', 'rollback', STABLE, PREVIOUS, {'bad_hash': True}, 'Checksum mismatch'),
            ('not-available', 'rollback', STABLE, PREVIOUS, {'unavailable': True}, 'Pinned stable package unavailable'),
            ('wrong-main-version', 'main', PREVIOUS, BETA, {}, 'Invalid stable version'),
            ('wrong-test-version', 'test', PREVIOUS, STABLE, {}, 'Invalid test version')):
        code, out, events = shell_case(root, name, branch, before, target, **kwargs)
        assert code != 0 and expected in out and ' --force-' not in events, (out, events)
        assert 'github.com/OliOli2013/PanelAIO-Plugin/releases/download/' not in events, events
    code, out, events = shell_case(root, 'failed-post-verify', 'rollback', STABLE, PREVIOUS, bad_after=True)
    assert code != 0 and 'Installed files have wrong version' in out, out


def exercise_ui():
    from test_dashboard import Session, setup
    setup()
    from Plugins.SystemPlugins.PanelAIO import runtime
    from Plugins.SystemPlugins.PanelAIO.data.navigation import LOOKUP

    class Panel(runtime.PanelAIO):
        def __init__(self):
            self.sess = Session()
            self.lang = 'PL'
            self.image_type = 'openatv'
            self._closed = False
            self._self_update_running = False

        def set_language(self, lang, persist=False):
            self.lang = lang

    panel = Panel()
    state = {'version': STABLE, 'operations': []}
    orig_read = runtime._read_local_version
    orig_run = runtime.run_command_in_background
    old_configfile = runtime.configfile
    channel = runtime.config.plugins.panelaio.update_channel

    class Saved(object):
        def save(self):
            state['config_saved'] = True

    def fake_run(session, title, commands, callback_on_finish=None, **options):
        state['operations'].append(commands)
        state['finish'] = callback_on_finish

    try:
        runtime._read_local_version = lambda *_: state['version']
        runtime.run_command_in_background = fake_run
        runtime.configfile = Saved()
        channel.value = 'test'
        assert LOOKUP['CMD:ROLLBACK_AIO_STABLE'] == 'start'
        panel.execute_action('Powrót do Stable', 'CMD:ROLLBACK_AIO_STABLE')
        assert panel.sess.last[2]['default'] is False
        panel.sess.callback(False)
        assert not state['operations'] and channel.value == 'test'
        panel._do_stable_rollback(True)
        assert len(state['operations']) == 1
        assert shlex.split(str(state['operations'][0][0])) == ['/bin/sh', os.path.join(runtime.PLUGIN_PATH, 'installer.sh'), 'rollback']
        state['finish']({'success': False})
        assert channel.value == 'test' and not state.get('config_saved')
        panel._do_stable_rollback(True)
        state['finish']({'success': True})  # missing file verification must not switch
        assert channel.value == 'test' and not state.get('config_saved')
        panel._do_stable_rollback(True)
        state['version'] = PREVIOUS
        state['finish']({'success': True})
        assert channel.value == 'stable' and state['config_saved']
        panel._do_stable_rollback(True)
        assert len(state['operations']) == 3
    finally:
        runtime._read_local_version = orig_read
        runtime.run_command_in_background = orig_run
        runtime.configfile = old_configfile


if __name__ == '__main__':
    root = tempfile.mkdtemp(prefix='aio-update-test-')
    try:
        exercise_shell(root)
        exercise_ui()
    finally:
        shutil.rmtree(root)
    print('OK | stable/test separation, opkg and dpkg rollback, pinned sources, locks, guards, post-install verification and confirmation on the remote')
