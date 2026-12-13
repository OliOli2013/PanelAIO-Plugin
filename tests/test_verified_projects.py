"""Simulate selection only. No package is downloaded or installed."""
import shlex
import tempfile
from test_install_report import Panel, runtime
from Plugins.SystemPlugins.PanelAIO.data.requested_installers import SUBTITLE_BUILDS, AIOHD_BUILDS

with tempfile.TemporaryDirectory() as root:
    ui = Panel(root)
    sent = []
    runtime.run_command_in_background = lambda session, title, commands, **kw: sent.append(shlex.split(commands[0]))
    runtime._should_record_recent = lambda action: False
    for fmt in ('ipk', 'deb'):
        runtime._command_exists = lambda tool: tool == ('opkg' if fmt == 'ipk' else 'dpkg')
        ui.execute_action('subtitles', 'CMD:INSTALL_AIO_SUBS')
        cmd = sent.pop()
        assert (cmd[2], cmd[-1]) == SUBTITLE_BUILDS[fmt]
        assert cmd[2].endswith('.' + fmt) and cmd[3] == '^enigma2-plugin-extensions-aionapisypl$'
    ui.execute_action('skin', 'CMD:INSTALL_AIOHD_NEXT')
    ui.sess.callback(None)
    assert not sent
    for choice in ui.sess.last[2]['list']:
        ui.sess.callback(choice)
    assert len(sent) == 2
    for cmd, (version, digest) in zip(sent, AIOHD_BUILDS):
        assert '/download/' + version + '/' in cmd[2] and cmd[-1] == digest and len(digest) == 64
        assert cmd[3] == '^enigma2-plugin-skins-aiohd-next$'
print('OK: tested skin choice, cancellation and both subtitle package formats')
