# -*- coding: utf-8 -*-
"""Metadata for INFO on a channel list, bound to the displayed catalogue row."""
from __future__ import absolute_import, unicode_literals

import datetime
import re
from collections import OrderedDict
from threading import RLock

try:
    _text_type = unicode
except NameError:
    _text_type = str

# The manifest and S4a loaders publish metadata on a background thread. A
# title+action key prevents notes for a new release at the same ZIP URL leaking
# onto an old row while a fresh catalogue is being loaded.
_rows = OrderedDict()
_lock = RLock()
_ARCHIVE_ACTIONS = ('archive:', 's4archive:')
_NOTES_DATE = re.compile(
    r'^(?:Wydanie|Aktualizacja|Release|Updated)\s+(\d{4}-\d{2}-\d{2}|\d{2}[.\-/]\d{2}[.\-/]\d{4})(?!\d)', re.I)


def _text(value):
    if isinstance(value, bytes):
        return value.decode('utf-8', 'replace')
    return value if isinstance(value, _text_type) else ''


def is_channel(action):
    return _text(action).startswith(_ARCHIVE_ACTIONS)


def _clean(value, limit):
    value = ' '.join(_text(value).split())
    # Enigma2 also accepts inline colour escapes. Catalogue metadata is text.
    value = ''.join(ch for ch in value if ch >= ' ' and ch != '\\')
    return value if len(value) <= limit else value[:limit - 1].rstrip() + '…'


def _date(value):
    value = _text(value).strip()
    if re.match(r'^\d{4}-\d{2}-\d{2}$', value):
        year, month, day = value.split('-')
    elif re.match(r'^\d{1,2}[.\-/ ]\d{1,2}[.\-/ ](?:\d{2}|\d{4})$', value):
        day, month, year = re.split(r'[.\-/ ]', value)
        if len(year) == 2:
            year = int(year) + (2000 if int(year) < 70 else 1900)
    else:
        return None
    try:
        return datetime.date(int(year), int(month), int(day))
    except ValueError:
        return None


def register(title, action, name, author='', release='', description='', source=''):
    """Remember only the metadata that accompanied this exact archive row."""
    if not is_channel(action):
        return
    key = (_text(title), _text(action))
    release_day = _date(release)
    author = _clean(author, 100)
    description = _clean(description, 640)
    notes_key = _NOTES_DATE.match(description)
    notes = ''
    if author.lower() == 'aio team':
        # The current manifest has a dated short description per variant.
        # Undated descriptions (or descriptions for another release) cannot be
        # presented as a changelog for this version.
        if release_day and notes_key and _date(notes_key.group(1)) == release_day:
            notes = description
        description = ''
    with _lock:
        _rows.pop(key, None)
        _rows[key] = (_clean(name, 512), author, release_day, description, notes, source)
        while len(_rows) > 1024:
            _rows.popitem(last=False)


def status_label(status, lang='PL'):
    labels = {
        'checking': ('Sprawdzam dostępność', 'Checking availability'),
        'available': ('Archiwum sprawdzone', 'Archive verified'),
        'unavailable': ('Źródło chwilowo niedostępne', 'Source temporarily unavailable'),
        'invalid': ('Archiwum nie przeszło sprawdzenia', 'Archive verification failed'),
    }
    default = ('Dostępność niesprawdzona', 'Availability not checked')
    return labels.get(status, default)[0 if lang == 'PL' else 1]


def details(title, action, lang='PL', status=None):
    """Return unclipped title and release facts as a scrollable INFO body."""
    with _lock:
        entry = _rows.get((_text(title), _text(action)))
    name, author, day, description, notes, source = entry or (
        _clean(title, 512), '', None, '', '', '')
    pl = lang == 'PL'
    unknown = 'Brak danych w katalogu' if pl else 'Not listed in the catalogue'
    date_label = (day.strftime('%d.%m.%Y' if pl else '%Y-%m-%d') if day else unknown)
    lines = [name, '',
             ('Autor: ' if pl else 'Author: ') + (author or unknown),
             ('Data wydania: ' if pl else 'Release date: ') + date_label,
             ('Dostępność: ' if pl else 'Availability: ') + status_label(status, lang)]
    if source:
        lines.append(('Katalog: ' if pl else 'Catalogue: ') + _clean(source, 100))
    if author.lower() == 'aio team':
        lines += ['', 'Zmiany w tym wydaniu:' if pl else 'Changes in this release:',
                  notes or ('Brak opisu zmian dla tej daty wydania.' if pl else
                            'No release notes for this date.')]
    elif description:
        lines += ['', description]
    return '\n'.join(lines)
