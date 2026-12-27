# -*- coding: utf-8 -*-
"""Build a shareable install report from known fields, never from raw logs."""
from __future__ import absolute_import, unicode_literals

import os
import re
import sys
import tempfile

from Plugins.SystemPlugins.PanelAIO.core.compatibility import ensure_unicode

_OPERATIONS = {
    'piconupdater': 'PiconUpdater',
    'myupdater': 'MyUpdater',
    'iptvdream': 'IPTV Dream',
    's4aupdater': 'S4aUpdater',
    'bmx': 'Bouquet Maker Xtream',
    'estalker': 'EStalker',
    'e2iplayer': 'E2iPlayer',
    'CMD:INSTALL_AIO_SUBS': 'AIO Napisy PL',
    'CMD:INSTALL_AIOHD_NEXT': 'AIOHD NEXT',
    'CMD:INSTALL_FURY_SKIN': 'FuryBiss',
    'CMD:INSTALL_JIHAD_SKIN': 'Jihad FHD',
    'CMD:INSTALL_JEDI_GITHUB': 'JediMakerXtream',
    'CMD:INSTALL_CHOCHO_GITHUB': 'ChocholousekPicons',
}
_PROJECTS = {
    'NeoRadio': 'NeoRadio (enigma2-plugin-extensions-neoradio)',
    'E2-Doctor-Plugin': 'E2 Doctor (enigma2-plugin-extensions-e2doctor)',
    'SimpleIPTV_EPG': 'Simple IPTV EPG',
    'PPChannelSync-Plugin': 'PP Channel Sync',
    'OpenCamView-Plugin': 'OpenCamView',
}
_IMAGES = {
    'openatv': 'OpenATV', 'openpli': 'OpenPLi', 'vti': 'VTi',
    'hyperion': 'Hyperion', 'openbh': 'OpenBH', 'dreamos': 'DreamOS',
}
_REASONS = {
    'lock': ('Inna instalacja jest już uruchomiona.', 'Another installation is already running.'),
    'arguments': ('Instalator odrzucił parametry.', 'The installer rejected its parameters.'),
    'download': ('Nie udało się pobrać pakietu lub instalatora.', 'The package or installer could not be downloaded.'),
    'validation': ('Plik nie przeszedł sprawdzania przed instalacją.', 'The file failed its pre-installation checks.'),
    'dependency': ('Brakuje narzędzia wymaganego przez instalator.', 'A tool required by the installer is missing.'),
    'checksum': ('Suma kontrolna pliku jest niezgodna.', 'The file checksum did not match.'),
    'verify': ('Nie potwierdzono poprawnej instalacji i wersji pakietu.', 'The installed package state and version could not be verified.'),
    'execute': ('Instalator został uruchomiony, ale zakończył się błędem.', 'The installer ran but exited with an error.'),
    'no_space': ('Za mało wolnego miejsca na odbiorniku.', 'There is not enough free space on the receiver.'),
    'missing_package': ('Menedżer pakietów nie znalazł pakietu.', 'The package manager could not find the package.'),
    'missing_dependency': ('Menedżer pakietów zgłosił brak wymaganych zależności.', 'The package manager reported missing dependencies.'),
    'unknown': ('Instalator nie podał rozpoznanego powodu błędu.', 'The installer did not provide a recognized reason for the failure.'),
}

def _read(path):
    if not path:
        return ''
    try:
        # Only known local files may be passed by the installation controller.
        with open(path, 'rb') as handle:
            return ensure_unicode(handle.read(8192))
    except (IOError, OSError):
        return ''


def _stage(status_path, result):
    status = _read(status_path).splitlines()
    if status:
        fields = status[0].rsplit('|', 2)
        if len(fields) == 3 and fields[0].startswith('ERROR|') and fields[2].startswith('log=') and fields[1] in _REASONS:
            return fields[1]
    # Match known diagnostic phrases. Never return the matching text or captures.
    detail = ' '.join(ensure_unicode(result.get(key, ''))[-4000:].lower()
                      for key in ('stderr', 'stdout', 'details'))
    for stage, phrases in (
            ('no_space', ('no space left on device', 'not enough space')),
            ('missing_package', ('unknown package', 'unable to locate package', 'cannot find package')),
            ('missing_dependency', ('cannot satisfy the following dependencies', 'dependency problems', 'unmet dependencies'))):
        if any(phrase in detail for phrase in phrases):
            return stage
    return 'unknown'


def _version(value):
    value = ensure_unicode(value).strip()
    if re.match(r'^\d{1,2}\.\d{1,3}(?:\.\d{1,3})?(?:(?:-r|-rc|~rc)\d{1,3})?\Z', value):
        return value
    return ''


def _image_version():
    text = _read('/etc/os-release')
    for line in text.splitlines():
        if line.startswith('VERSION_ID='):
            value = _version(line.partition('=')[2].strip().strip('"\''))
            if value:
                return value
    return ''


def operation_name(action='', operation='', lang='PL'):
    value = _OPERATIONS.get(operation)
    if value:
        return value
    action = ensure_unicode(action)
    if action in _OPERATIONS:
        return _OPERATIONS[action]
    if action.startswith('feed:'):
        from Plugins.SystemPlugins.PanelAIO.data.catalog import ROWS
        key = action.partition(':')[2]
        for row in ROWS:
            if key == row[0]:
                return (row[1] if lang == 'PL' else row[2]).split(' — ', 1)[0]
    # Only curated identities may contribute project names to the report.
    spec = action.partition(':')[2].partition('|')[0]
    for repository, label in _PROJECTS.items():
        bases = ('https://raw.githubusercontent.com/OliOli2013/' + repository + '/',
                 'https://github.com/OliOli2013/' + repository + '/')
        if any(spec.startswith(prefix) for prefix in bases):
            return label
    return 'Instalator wtyczki lub skórki' if lang == 'PL' else 'Plugin or skin installer'


def build(result, action='', operation='', status_path=None, panel_version='', image_type='', lang='PL'):
    result = result if isinstance(result, dict) else {}
    pl = lang == 'PL'
    unknown = 'nie ustalono' if pl else 'unknown'
    image = _IMAGES.get(image_type, unknown)
    image_version = _image_version()
    if image_version:
        image += ' ' + image_version
    stage = _stage(status_path, result)
    code = ensure_unicode(result.get('returncode', '')).strip()
    if not re.match(r'^-?\d{1,3}\Z', code):
        code = unknown
    title = 'AIO Panel: raport nieudanej instalacji' if pl else 'AIO Panel: installation failure report'
    return '\n'.join((
        title, '',
        ('Pakiet/projekt: ' if pl else 'Package/project: ') + operation_name(action, operation, lang),
        ('System: ' if pl else 'Image: ') + image,
        'AIO Panel: ' + (_version(panel_version) or unknown),
        'Python: %d.%d' % (sys.version_info[0], sys.version_info[1]),
        ('Kod zakończenia: ' if pl else 'Exit code: ') + code,
        ('Błąd: ' if pl else 'Error: ') + _REASONS[stage][0 if pl else 1],
    )) + '\n'


def save(report, directory):
    if not os.path.isdir(directory):
        try:
            os.makedirs(directory)
        except OSError:
            if not os.path.isdir(directory):
                raise
    fd, path = tempfile.mkstemp(prefix='aio_install_report_', suffix='.txt', dir=directory)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(ensure_unicode(report).encode('utf-8'))
    except Exception:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    return path
