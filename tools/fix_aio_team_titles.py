#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Targeted AIO Panel 18.2.4 display-only hotfix for an installed Py3 receiver."""
import argparse
import os
import pathlib
import shutil
import stat
import tempfile

HELPER = "def _format_repo_archive_title(name, author, version):\n    # AIO Team's own list names already include the author and release date.\n    # Preserve the date metadata for sorting/INFO; display it only once.\n    if author.lower() == 'aio team' and name.lower().startswith('aio team '):\n        title = ' '.join(name.replace('(', ' ').replace(')', ' ').split())\n        for pattern in ('%Y-%m-%d', '%d.%m.%Y'):\n            try:\n                day = datetime.datetime.strptime(version, pattern)\n                date_label = day.strftime('%d.%m.%Y')\n                title = re.sub(r'\\s+(?:\\d{4}-\\d{2}-\\d{2}|\\d{2}\\.\\d{2}\\.\\d{4})$', '', title)\n                return u'📡 {} {}'.format(title, date_label)\n            except ValueError:\n                pass\n        return u'📡 {}'.format(title)\n    return '📡 {} - {} ({})'.format(name, author, version)\n\n\n"
ANCHOR = "def _get_lists_from_repo_sync(cache_only=False):"
OLD = "                menu_title = '📡 {} - {} ({})'.format(name, author, version)"
NEW = '                menu_title = _format_repo_archive_title(name, author, version)'


def fix(path, check=False):
    version = path.with_name('version.txt').read_text(encoding='utf-8').strip()
    if version != '18.2.4':
        raise ValueError('STOP: expected AIO Panel 18.2.4; found ' + version)
    original = path.read_bytes()
    source = original.decode('utf-8')
    if HELPER in source and source.count(NEW) == 1:
        print('OK: poprawka jest juz obecna.')
        return
    if (source.count(ANCHOR) != 1 or source.count(OLD) != 1 or
            'def _format_repo_archive_title(' in source):
        raise ValueError('STOP: inna wersja runtime.py lub juz zmieniony kod.')
    updated = source.replace(ANCHOR, HELPER + ANCHOR, 1).replace(OLD, NEW, 1)
    compile(updated, str(path), 'exec')
    if check:
        print('OK: mozna bezpiecznie zastosowac poprawke.')
        return
    backup = path.with_name('runtime.py.before-aio-team-titles.bak')
    if backup.exists():
        raise ValueError('STOP: istnieje juz kopia ' + str(backup))
    mode = stat.S_IMODE(path.stat().st_mode)
    with backup.open('xb') as out:
        out.write(original)
    shutil.copystat(str(path), str(backup))
    fd, temp = tempfile.mkstemp(prefix='.runtime-aio-team-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(updated.encode('utf-8'))
            out.flush()
            os.fsync(out.fileno())
        os.chmod(temp, mode)
        os.replace(temp, str(path))
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    print('OK: nazwy poprawione. Zrestartuj GUI. Kopia: ' + str(backup))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='check only')
    parser.add_argument('--runtime', type=pathlib.Path,
        default=pathlib.Path('/usr/lib/enigma2/python/Plugins/SystemPlugins/PanelAIO/runtime.py'))
    args = parser.parse_args()
    try:
        fix(args.runtime, args.check)
    except (OSError, ValueError, SyntaxError) as err:
        parser.exit(1, str(err) + '\n')
