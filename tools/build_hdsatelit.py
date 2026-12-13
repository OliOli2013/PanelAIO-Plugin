#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a restricted HD Satelit edition from the *same* AIO Panel sources.

Neither the upstream source tree nor its standard release artifacts are modified.
The restriction is applied to a throw-away source snapshot. No third-party
installer is executed while building. Python 3.8+ on the build machine.
"""
from __future__ import print_function
import argparse
import fnmatch
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from . import build_hdsatelit_ci as edition
else:
    import build_hdsatelit_ci as edition

PKG = edition.PKG
SKIP = ('build_ipk.sh','build_deb.sh','SHA256SUMS.txt','release-info.json','AIO_18*','TEST_*','GITKRAKEN_*')
SOURCE_DIRS = ('assets', 'core', 'data', 'ui')
ROOT_SUFFIXES = {'.py', '.sh', '.png', '.jpg', '.jpeg', '.txt', '.json'}

def run(cmd, cwd=None):
    print('+', ' '.join(str(x) for x in cmd), flush=True)
    subprocess.run([str(x) for x in cmd], cwd=cwd, check=True)

def stage_repo(source, root):
    if not (source/'runtime.py').is_file() or not (source/'control'/'control').is_file():
        raise RuntimeError('Select AIO Panel repository root containing runtime.py and control/control')
    for directory in SOURCE_DIRS:
        if not (source/directory).is_dir():
            raise RuntimeError('Missing source directory: ' + directory)
        shutil.copytree(source/directory, root/directory, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.pyo'))
    for item in source.iterdir():
        if item.is_file() and not any(fnmatch.fnmatchcase(item.name, pat) for pat in SKIP) and (item.suffix.lower() in ROOT_SUFFIXES or item.name in ('LICENSE', 'oscam.dvbapi.poland')):
            shutil.copy2(item, root/item.name)
    shutil.copytree(source/'control', root/'control')
    if not (root/'LICENSE').is_file():
        raise RuntimeError('Missing license')
    version = (root/'version.txt').read_text(encoding='utf-8').strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-r\d+)?', version):
        raise RuntimeError('Invalid source version: '+version)
    control = (root/'control'/'control').read_text(encoding='utf-8')
    if ('Package: '+PKG+'\n') not in control or ('Version: '+version+'\n') not in control:
        raise RuntimeError('Unexpected control package name/version')
    return version

def assert_hds2_policy(root):
    policy = {}
    exec(compile((root/'core/edition_policy.py').read_bytes(), str(root/'core/edition_policy.py'), 'exec'), policy)
    for action in ('CMD:INSTALL_SOFTCAM_SCRIPT', 'CMD:INSTALL_JIHAD_SKIN', 'CMD:INSTALL_ADULT_XXX',
                   'remote_script:http://updates.mynonpublic.com/oea/feed',
                   'https://raw.githubusercontent.com/ahmeds200917/A.Shawky/main/jihad.ipk',
                   'https://raw.githubusercontent.com/Belfagor2005/xxxplugin/main/installer.sh'):
        if not policy['is_blocked_action'](action):
            raise RuntimeError('Missing HD Satelit installer guard: ' + action)
    for permitted in ('CMD:SUPER_SETUP_WIZARD', 'CMD:INSTALL_BEST_OSCAM', 'CMD:INSTALL_LEVI45_OSCAM', 'CMD:INSTALL_PHUB'):
        if policy['is_blocked_action'](permitted):
            raise RuntimeError('Unexpected block of permitted feature: ' + permitted)
    for forbidden in ('http://updates.mynonpublic.com/oea/feed',
                      'raw.githubusercontent.com/ahmeds200917/A.Shawky',
                      'raw.githubusercontent.com/Belfagor2005/xxxplugin'):
        for file in root.rglob('*'):
            if file.is_file() and (file.suffix in ('.py', '.sh') or file.name == 'EDITION_HDSATELIT.txt'):
                if forbidden in file.read_text(encoding='utf-8', errors='replace'):
                    raise RuntimeError('Forbidden installer source remains in HD package: '+str(file))
    runtime = (root/'runtime.py').read_text(encoding='utf-8')
    if "'install_softcam', 'install_oscam'" in runtime:
        raise RuntimeError('Wizard continues to select the external feed')
    if "self.steps = [step for step in (steps or []) if step != 'install_softcam']" not in runtime:
        raise RuntimeError('Wizard missing external-feed step filter')
    sh = root/'install_softcam_feed_safe.sh'
    r = subprocess.run(['/bin/sh', str(sh)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode != 77:
        raise RuntimeError('Softcam installer is not fail closed')
    osc = (root/'install_oscam_emu_script.sh').read_text(encoding='utf-8')
    if 'install_softcam_feed_safe.sh' in osc or '--force-overwrite' in osc:
        raise RuntimeError('Unsafe OSCam fallback is still active')
    print('PASS: hds2 installer restrictions, wizard, official-feed-only OSCam')

def syntax_and_selftest(root):
    for path in sorted(root.rglob('*.py')):
        if '__pycache__' in path.parts:
            continue
        try:
            compile(path.read_bytes(), str(path), 'exec')
        except Exception as e:
            raise RuntimeError('Python syntax failed: %s %s' % (path, e))
    for path in sorted(root.rglob('*.sh')):
        run(['/bin/sh', '-n', path])
    run([sys.executable, root/'core'/'selftest.py', root])
    pol = {}
    exec(compile((root/'core'/'edition_policy.py').read_bytes(), str(root/'core'/'edition_policy.py'), 'exec'), pol)
    for action in pol['BLOCKED']:
        assert pol['is_blocked_action'](action), 'not blocked: '+action
    assert not pol['is_blocked_action']('CMD:INSTALL_LEVI45_OSCAM')
    assert not pol['is_blocked_action']('CMD:SUPER_SETUP_WIZARD')
    assert not pol['is_blocked_action']('CMD:UPDATE_SRVID')
    sample = [('Blocked', 'CMD:INSTALL_SOFTCAMKEY_ONLINE'), ('Allowed', 'CMD:INSTALL_LEVI45_OSCAM')]
    assert pol['filter_items'](sample) == sample[1:]
    runtime = (root/'runtime.py').read_text(encoding='utf-8')
    # Verify policy attachment at both entry and execution levels. Build fails closed.
    for required in ('if _hds_blocked_action(action):', 'tabs = _hds_filter_tabs(tabs)',
                     'def _start_update_check(self, manual):', 'def _do_update_action(self, confirmed):',
                     "if kind == 'softcamkey':", 'HD Satelit feed', 'def install_softcam_key_online(self):'):
        if required not in runtime:
            raise RuntimeError('Missing edition policy gate: ' + required)
    for bad in ('MOHAMED19OS/SoftCam_Emu', 'islam-2412/FuryBiss'):
        if any(bad in x.read_text(encoding='utf-8', errors='ignore') for x in root.rglob('*.py')):
            raise RuntimeError('Unsafe external source still present: '+bad)
    assert 'exit 77' in (root/'installer.sh').read_text()
    assert 'exit 77' in (root/'install_fury_package.sh').read_text()
    print('PASS: HD Satelit policy + Python syntax + shell syntax + original AIO self-test')

def main():
    p = argparse.ArgumentParser(description='Build official-feed-ready HD Satelit edition from AIO Panel sources.')
    p.add_argument('--edition', required=True, choices=['hdsatelit'], help='explicit build switch; never changes the regular edition')
    p.add_argument('--source-only', action='store_true', help='export only transformed source ZIP for OpenEmbedded/BitBake (no IPK/DEB)')
    p.add_argument('--source', default='.', help='AIO Panel repository root')
    p.add_argument('--out', default=None, help='output folder (default: SOURCE/dist-hdsatelit)')
    args = p.parse_args()
    source = Path(args.source).resolve()
    out = Path(args.out).resolve() if args.out else source/'dist-hdsatelit'
    if source == out or out == source/'release' or source/'release' in out.parents:
        raise RuntimeError('Do not write into the standard release folder')
    if args.source_only and out.exists() and any(p.suffix in ('.ipk','.deb') for p in out.iterdir()):
        raise RuntimeError('Use a separate directory for the source archive')
    with tempfile.TemporaryDirectory(prefix='aio-hds-edition-') as w:
        stage = Path(w)/'source'
        stage.mkdir()
        version = stage_repo(source, stage)
        # Both entry points must impose exactly the same feed restrictions.
        edition.harden(stage, version)
        edition.check_policy(stage)
        for flag in ('--write-manifest', '--package'):
            run([sys.executable, stage/'core'/'python_syntax_check.py', flag, stage])
        syntax_and_selftest(stage)
        assert_hds2_policy(stage)
        dist = Path(w)/'dist'
        files = edition.make_archives(stage, dist, version, args.source_only)
        if not args.source_only:
            edition.verify_files(dist, edition.edition_versions(version)[0])
            ipk = next(item for item in files if item.suffix == '.ipk')
            run([sys.executable, stage/'core'/'ipk_validator.py', ipk, '^'+PKG+'$'])
        out.mkdir(parents=True, exist_ok=True)
        for item in files + [dist/'SHA256SUMS.txt']:
            shutil.copy2(item, out/item.name)
            print('READY:', out/item.name, item.stat().st_size, 'bytes')
        print('WARNING: runtime on a real HD Satelit receiver still requires physical testing.')
if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print('BUILD FAILED (no standard release modified):', e, file=sys.stderr)
        sys.exit(1)
