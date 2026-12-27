# -*- coding: utf-8 -*-
from __future__ import absolute_import, unicode_literals

"""Read-only, bounded status checks for the first three AIO Team projects."""
import errno
import io
import json
import os
import re
import ssl
import stat
import sys
try:
    from urllib.request import Request, urlopen
except ImportError:
    from urllib2 import Request, urlopen

from Plugins.SystemPlugins.PanelAIO.core.compatibility import ensure_str, ensure_unicode

_OWNER = 'OliOli2013'
_GITHUB = 'https://github.com/' + _OWNER + '/'
_RAW = 'https://raw.githubusercontent.com/' + _OWNER + '/'
_PLUGIN_ROOT = '/usr/lib/enigma2/python/Plugins'
_RELEASES = 'https://api.github.com/repos/' + _OWNER + '/'
_TIMEOUT = 4
_SLUGS = ('NeoRadio', 'PiconUpdater', 'E2-Doctor-Plugin')
_VERSION = re.compile(r'^v?([0-9]{1,5}(?:\.[0-9]{1,5}){1,3})$')
_VERSION_ASSIGNMENT = re.compile(r'^PLUGIN_VERSION\s*=\s*[\x27\x22]([^\x27\x22\r\n]+)[\x27\x22]', re.M)
_PROJECT = {
    'NeoRadio': {
        'name': 'NeoRadio', 'folder': 'NeoRadio', 'package': 'enigma2-plugin-extensions-neoradio',
        'files': ('__init__.py', 'plugin.py'), 'package_manager': True},
    'PiconUpdater': {
        'name': 'PiconUpdater', 'folder': 'PiconUpdater', 'package': 'enigma2-plugin-extensions-piconupdater',
        'files': ('version',), 'python3': True},
    'E2-Doctor-Plugin': {
        'name': 'E2 Doctor', 'folder': 'E2Doctor', 'package': 'enigma2-plugin-extensions-e2doctor',
        'files': ('__init__.py', 'plugin.py'), 'python3': True, 'package_manager': True},
}

_LABELS = {
    'PL': {
        'unknown': 'Nie sprawdzono', 'installed': 'Zainstalowana', 'not_installed': 'Niezainstalowana',
        'update': 'Dostępna aktualizacja', 'incompatible': 'Niezgodna z tym systemem',
        'local': 'Zainstalowana wersja', 'remote': 'Dostępna wersja', 'source': 'Źródło',
        'notes': 'Zmiany', 'reason': 'Powód', 'no_notes': 'Brak opisu wydania.',
        'no_local_version': 'Wykryto wtyczkę, ale nie odczytano jej wersji.',
        'no_remote_version': 'Nie można potwierdzić dostępnej wersji.',
        'unknown_compat': 'Zgodność z Pythonem 2 nie została potwierdzona.',
        'python3': 'Wymaga Pythona 3.', 'opkg': 'Ten instalator wymaga OPKG.',
        'package_manager': 'Instalacja wymaga OPKG lub DPKG.',
        'local_unknown': 'Nie można sprawdzić plików wtyczki.'},
    'EN': {
        'unknown': 'Not checked', 'installed': 'Installed', 'not_installed': 'Not installed',
        'update': 'Update available', 'incompatible': 'Incompatible with this system',
        'local': 'Installed version', 'remote': 'Available version', 'source': 'Source',
        'notes': 'Changes', 'reason': 'Reason', 'no_notes': 'No release notes available.',
        'no_local_version': 'The plugin is installed, but its version could not be read.',
        'no_remote_version': 'The available version could not be verified.',
        'unknown_compat': 'Python 2 compatibility has not been verified.',
        'python3': 'Python 3 is required.', 'opkg': 'This installer requires OPKG.',
        'package_manager': 'The installer requires OPKG or DPKG.',
        'local_unknown': 'The installed plugin files could not be checked.'},
}


def project_for_action(action):
    value = ensure_unicode(action)
    if value == 'CMD:INSTALL_PICON_UPDATER':
        return 'PiconUpdater'
    if value.split('|', 1)[0] == 'safe_ipk:' + _GITHUB + 'NeoRadio/releases/latest/download/enigma2-plugin-extensions-neoradio_all.ipk':
        return 'NeoRadio'
    if value == 'remote_script:' + _RAW + 'E2-Doctor-Plugin/main/installer.sh':
        return 'E2-Doctor-Plugin'
    return value if value in _SLUGS else None


def _version(value):
    match = _VERSION.match(ensure_unicode(value).strip())
    if not match:
        return None
    return match.group(1)


def _version_key(value):
    parts = tuple(int(part) for part in value.split('.'))
    return parts + (0,) * (4 - len(parts))


def _read(path, limit):
    with io.open(path, 'r', encoding='utf-8', errors='replace') as handle:
        return handle.read(limit)


def _is_file(path):
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except OSError as exc:
        if exc.errno not in (errno.ENOENT, errno.ENOTDIR):
            raise
        return False


def _installed(project, root):
    known_absence = False
    candidate_found = False
    found = []
    for group in ('Extensions', 'SystemPlugins'):
        base = os.path.join(root, group)
        directory = os.path.join(base, project['folder'])
        try:
            if os.path.isdir(base):
                known_absence = True
            if not any(_is_file(os.path.join(directory, 'plugin' + ext))
                       for ext in ('.py', '.pyc', '.pyo')):
                continue
            candidate_found = True
            for filename in project['files']:
                path = os.path.join(directory, filename)
                if not _is_file(path):
                    continue
                text = _read(path, 8192)
                if filename.endswith('.py'):
                    match = _VERSION_ASSIGNMENT.search(text)
                    text = match.group(1) if match else ''
                parsed = _version(text)
                if parsed:
                    found.append(parsed)
                    break
        except (OSError, IOError, ValueError):
            return None, None
    if candidate_found:
        return True, found[0] if found and len(set(found)) == 1 else None
    return (False if known_absence else None), None


def _has_program(name):
    for directory in ('/usr/bin', '/bin', '/usr/sbin', '/sbin'):
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return True
    return False


def local_project_status(action, root=_PLUGIN_ROOT, python_major=None, has_program=None):
    slug = project_for_action(action)
    if not slug:
        return None
    project = _PROJECT[slug]
    major = sys.version_info[0] if python_major is None else python_major
    check = _has_program if has_program is None else has_program
    present, installed = _installed(project, root)
    reason = ''
    compatibility = 'not_checked'
    if project.get('python3') and major < 3:
        reason = 'python3'
    elif project.get('opkg') and not check('opkg'):
        reason = 'opkg'
    elif project.get('package_manager') and not (check('opkg') or check('dpkg')):
        reason = 'package_manager'
    if reason:
        compatibility = 'incompatible'
    elif project.get('python3') and major >= 3:
        compatibility = 'requirements_met'
    elif major < 3:
        compatibility = 'unknown_compat'
    state = 'incompatible' if reason else ('installed' if present is True else ('not_installed' if present is False else 'unknown'))
    return {
        'slug': slug, 'name': project['name'], 'package': project['package'], 'state': state,
        'present': present, 'installed': installed, 'available': None, 'reason': reason,
        'source': _GITHUB + slug, 'notes': [], 'notes_en': [], 'checked_remote': False,
        'compatibility': compatibility,
    }


def _fetch(url, limit):
    if not url.startswith((_RAW, _RELEASES)):
        raise ValueError('Invalid metadata source')
    # Old Python installations must still validate TLS. Never retry without it.
    if not hasattr(ssl, 'create_default_context'):
        raise ValueError('Verified HTTPS is unavailable')
    headers = {'User-Agent': 'AIO-Panel-Enigma2', 'Accept': 'application/json' if url.startswith(_RELEASES) else 'text/plain'}
    response = urlopen(Request(ensure_str(url), headers=headers), timeout=_TIMEOUT, context=ssl.create_default_context())
    try:
        if not read_url_matches(response.geturl(), url):
            raise ValueError('Unexpected metadata redirect')
        payload = response.read(limit + 1)
        if len(payload) > limit:
            raise ValueError('Metadata exceeds size limit')
        return ensure_unicode(payload)
    finally:
        response.close()


def read_url_matches(actual, expected):
    return ensure_unicode(actual) == ensure_unicode(expected)


def _clean_notes(value):
    items = value if isinstance(value, list) else ensure_unicode(value).splitlines()
    result = []
    for item in items[:50]:
        line = re.sub(r'[\x00-\x1f\x7f]', '', ensure_unicode(item).strip())
        line = re.sub(r'^\s*(?:[-*+]\s+|#{1,6}\s+)', '', line)
        if line and not line.startswith(('#', '<', '!', '```')) and len(line) > 10:
            result.append(line[:190])
        if len(result) == 3:
            break
    return result


def _optional_notes(fetch, url, release_version):
    try:
        text = fetch(url, 65536)
    except Exception:
        return []
    lines = text.splitlines()
    if not lines or not re.search(r'(?<![.0-9])' + re.escape(release_version) + r'(?![.0-9])', lines[0]):
        return []
    entry = []
    for line in lines[1:]:
        if line.startswith('PiconUpdater '):
            break
        if line.startswith(('- ', '* ')):
            entry.append(line)
    return _clean_notes(entry)


def _release_metadata(slug, fetch):
    if slug == 'NeoRadio':
        payload = json.loads(fetch(_RELEASES + slug + '/releases/latest', 65536))
        tag = ensure_unicode(payload.get('tag_name'))
        version = _version(tag)
        assets = payload.get('assets', [])
        expected = 'enigma2-plugin-extensions-neoradio_all.ipk'
        if not version or payload.get('draft') or payload.get('prerelease') or not any(
                isinstance(asset, dict) and asset.get('name') == expected for asset in assets):
            raise ValueError('No verified NeoRadio release')
        notes = _clean_notes(payload.get('body'))
        if not notes:
            path = _RAW + slug + '/main/CHANGELOG_' + version.replace('.', '_') + '.md'
            notes = _optional_notes(fetch, path, version)
        return version, _GITHUB + slug + '/releases/tag/' + tag, notes, []
    if slug == 'PiconUpdater':
        base = _RAW + slug + '/main/'
        version = _version(fetch(base + 'version', 512))
        if not version:
            raise ValueError('No verified PiconUpdater version')
        return version, _GITHUB + slug + '/blob/main/version', _optional_notes(fetch, base + 'changelog', version), []
    manifest = json.loads(fetch(_RAW + slug + '/main/update.json', 16384))
    version = _version(manifest.get('version'))
    package = 'enigma2-plugin-extensions-e2doctor_' + ensure_unicode(version) + '_all.ipk'
    if not version or manifest.get('min_python') != 3 or manifest.get('download_url') != _RAW + slug + '/main/releases/' + package:
        raise ValueError('No verified E2 Doctor release')
    return version, _GITHUB + slug + '/blob/main/update.json', _clean_notes(manifest.get('notes')), _clean_notes(manifest.get('notes_en'))


def collect_project_status(action, root=_PLUGIN_ROOT, python_major=None, has_program=None, fetch=None):
    result = local_project_status(action, root=root, python_major=python_major, has_program=has_program)
    if result is None:
        return None
    result['checked_remote'] = True
    try:
        version, source, notes, notes_en = _release_metadata(result['slug'], _fetch if fetch is None else fetch)
    except Exception:  # Network, TLS, HTTP and format errors preserve local state.
        return result
    result.update(available=version, source=source, notes=notes, notes_en=notes_en)
    installed = result['installed']
    if result['state'] == 'installed' and installed and _version_key(version) > _version_key(installed):
        result['state'] = 'update'
    return result


def _language(lang):
    return _LABELS['PL' if lang == 'PL' else 'EN']


def status_summary(result, lang='PL'):
    return _language(lang).get(result['state'], '') if result else ''


def status_details(result, lang='PL'):
    if not result:
        return ''
    labels = _language(lang)
    lines = [status_summary(result, lang)]
    lines.append('%s: %s' % (labels['local'], result['installed'] or (
        labels['not_installed'] if result['present'] is False else labels['unknown'])))
    lines.append('%s: %s' % (labels['remote'], result['available'] or labels['unknown']))
    lines.append('%s: %s' % (labels['source'], result['source']))
    if result['reason']:
        lines.append('%s: %s' % (labels['reason'], labels[result['reason']]))
    elif result['compatibility'] == 'unknown_compat':
        lines.append(labels['unknown_compat'])
    if result['present'] is True and not result['installed']:
        lines.append(labels['no_local_version'])
    elif result['present'] is None:
        lines.append(labels['local_unknown'])
    if result['checked_remote'] and not result['available']:
        lines.append(labels['no_remote_version'])
    if result['available']:
        notes = result['notes'] if lang == 'PL' else (result['notes_en'] or result['notes'])
        lines.extend(('', labels['notes'] + ':'))
        lines.extend(('- ' + note for note in notes) if notes else (labels['no_notes'],))
    return '\n'.join(lines)
