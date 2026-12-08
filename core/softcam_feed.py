# -*- coding: utf-8 -*-
"""Read candidates from the receiver's cached package indexes only."""
from __future__ import absolute_import, unicode_literals

import glob
import gzip
import os
import re
import subprocess
import zlib
from threading import Thread

PACKAGES = (
    ('oscam_master_zeroconf', ('enigma2-plugin-softcams-oscam-master-zeroconf',
                             'oscam-master-zeroconf')),
    ('ncam', ('enigma2-plugin-softcams-ncam', 'enigma2-plugin-softcams-ncam-emu',
              'softcam-ncam', 'ncam')),
)
_VERSION = re.compile(r'^[0-9][A-Za-z0-9.+:~_-]{0,127}\Z')
_OSCAM_REV = re.compile(r'(?<!\d)([0-9]{5,6})(?!\d)')
_NCAM_RELEASE = re.compile(r'(?<![A-Za-z0-9])([0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,3})?)(?![0-9.])')


def valid_version(value):
    return bool(value and _VERSION.match(value))


def display_version(kind, version):
    """Remove packaging epochs/revisions without changing the install pin."""
    value = version.split(':', 1)[-1]
    match = (_OSCAM_REV if kind == 'oscam_master_zeroconf' else _NCAM_RELEASE).search(value)
    return match.group(1) if match else value


def _available(program):
    for directory in os.environ.get('PATH', os.defpath).split(os.pathsep):
        path = os.path.join(directory, program)
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return True
    return False


def _run(args, timeout=6):
    env = os.environ.copy()
    env['LC_ALL'] = 'C'
    pipe = subprocess.PIPE
    try:
        p = subprocess.Popen(args, stdout=pipe, stderr=pipe, env=env)
    except OSError:
        return 127, ''
    output = []

    def collect():
        try:
            stdout, _ = p.communicate()
            output.append(stdout.decode('utf-8', 'replace'))
        except (IOError, OSError):
            pass

    thread = Thread(target=collect)
    thread.daemon = True
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        try:
            p.kill()
        except OSError:
            pass
        thread.join(1)
        return 124, ''
    return p.returncode, output[0] if output else ''


# Some opkg builds include installed-only records in "list"/"info".
# Read only the indexes named by actual configured src entries, never status.
_INDEX_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z')
_OPKG_LISTS = ('/var/lib/opkg/lists', '/var/opkg-lists', '/tmp/opkg-lists')
_INDEX_LIMIT = 64 * 1024 * 1024


def _opkg_sources(config_root):
    config_paths = [os.path.join(config_root, 'opkg.conf')]
    config_paths += sorted(glob.glob(os.path.join(config_root, 'opkg', '*.conf')))
    sources, directories, used = [], [], set()
    for path in config_paths:
        real_path = os.path.realpath(path)
        if real_path in used:
            continue
        used.add(real_path)
        try:
            with open(path, 'rb') as config:
                raw = config.read(256 * 1024 + 1)
            if len(raw) > 256 * 1024:
                continue
        except (IOError, OSError):
            continue
        for line in raw.decode('utf-8', 'replace').splitlines():
            parts = line.partition('#')[0].split()
            if len(parts) < 3:
                continue
            if parts[0] in ('src', 'src/gz') and _INDEX_NAME.match(parts[1]):
                if parts[1] not in sources:
                    sources.append(parts[1])
            elif parts[:2] == ['option', 'lists_dir'] or parts[0] == 'lists_dir':
                directory = parts[2].strip('\'"')
                if os.path.isabs(directory):
                    directories.append(directory)
    # opkg uses the first explicitly supplied option; do not read another
    # standard directory when a configured one is missing or empty.
    return sources, (directories[0] if directories else None)


def _opkg_index(path, packages, architectures):
    result = []
    fields = {}
    total = 0

    def finish():
        name, version = fields.get('Package'), fields.get('Version')
        if (name in packages and valid_version(version) and fields.get('Filename')
                and fields.get('Architecture') in architectures):
            result.append((name, version))
        fields.clear()

    with open(path, 'rb') as raw:
        magic = raw.read(2)
        raw.seek(0)
        feed = gzip.GzipFile(fileobj=raw) if magic == b'\x1f\x8b' else raw
        try:
            while True:
                line = feed.readline(65537)
                total += len(line)
                if len(line) > 65536 or total > _INDEX_LIMIT:
                    return []
                if not line:
                    break
                if not line.strip():
                    finish()
                elif line.startswith((b'Package:', b'Version:', b'Architecture:', b'Filename:')):
                    field, value = line.decode('utf-8', 'replace').split(':', 1)
                    fields[field] = value.strip()
            finish()
        finally:
            if feed is not raw:
                feed.close()
    return result


def _opkg_indexed(packages, run, config_root='/etc'):
    sources, directory = _opkg_sources(config_root)
    if not sources:
        return {}
    if directory is None:
        directory = next((path for path in _OPKG_LISTS if os.path.isdir(path)), None)
    if directory is None:
        return {}
    status, arches = run(['opkg', 'print-architecture'])
    if status != 0:
        return {}
    architectures = set()
    for line in arches.splitlines():
        bits = line.split()
        if len(bits) == 3 and bits[0] == 'arch' and bits[2].isdigit() and int(bits[2]) > 0:
            architectures.add(bits[1])
    result = {}
    if not architectures:
        return result
    for name in sources:
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        try:
            for package, version in _opkg_index(path, packages, architectures):
                versions = result.setdefault(package, [])
                if version not in versions:
                    versions.append(version)
        except (IOError, OSError, EOFError, zlib.error):
            continue
    return result


def _apt_candidates(packages, run):
    status, policy = run(['apt-cache', 'policy'] + list(packages))
    if status != 0:
        return {}
    status, madison = run(['apt-cache', 'madison'] + list(packages))
    if status != 0:
        return {}
    advertised = set()
    for line in madison.splitlines():
        fields = [part.strip() for part in line.split('|', 2)]
        if len(fields) == 3 and fields[0] in packages and valid_version(fields[1]) and fields[2]:
            advertised.add((fields[0], fields[1]))

    # Policy decides the actual candidate (including apt preferences).
    # Madison confirms it is in an index, not just /var/lib/dpkg/status.
    chosen = {}
    current = None
    for line in policy.splitlines():
        if line and not line[0].isspace():
            name = line.strip().rstrip(':')
            current = name if name in packages else None
        elif current and line.strip().startswith('Candidate:'):
            version = line.strip().split(':', 1)[1].strip()
            if (current, version) in advertised:
                chosen[current] = version
    return chosen


def _newer(manager, left, right, run):
    if left == right:
        return False
    if manager == 'opkg':
        command = ['opkg', 'compare-versions', left, '>>', right]
    else:
        command = ['dpkg', '--compare-versions', left, 'gt', right]
    status, _ = run(command)
    return status == 0


def feed_candidates(run=None, available=None, config_root='/etc'):
    """Return each present allowlisted candidate and its display/install version.

    opkg is the package manager on the usual Enigma2 receiver distributions;
    use APT only when opkg is absent. Never refresh indexes or use the network.
    """
    run = run or _run
    available = available or _available
    names = tuple(name for kind, allowed in PACKAGES for name in allowed)
    if available('opkg'):
        manager = 'opkg'
        indexed = _opkg_indexed(names, run, config_root)
    elif available('apt-cache') and available('apt-get') and available('dpkg'):
        manager = 'apt'
        indexed = dict((name, [version]) for name, version in _apt_candidates(names, run).items())
    else:
        return {}

    result = {}
    for kind, allowed in PACKAGES:
        best = None
        for name in allowed:
            for version in indexed.get(name, ()):
                if best is None or _newer(manager, version, best[1], run):
                    best = (name, version)
        if best:
            name, version = best
            result[kind] = {'manager': manager, 'package': name, 'version': version,
                            'display_version': display_version(kind, version)}
    return result


def feed_candidate(kind, run=None, available=None, config_root='/etc'):
    return feed_candidates(run=run, available=available, config_root=config_root).get(kind)
