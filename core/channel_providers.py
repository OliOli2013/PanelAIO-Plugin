# -*- coding: utf-8 -*-
"""Provider catalogues. No network work during panel startup."""
from __future__ import unicode_literals

import datetime
import re

VHANNIBAL_SITE = 'https://www.vhannibal.net/index.php'
CIEFP_REPO = 'ciefp/ciefpsettings-enigma2-zipped'
CIEFP_API = 'https://api.github.com/repos/' + CIEFP_REPO + '/contents/'
_FILE = re.compile(
    r'^ciefp-E2-((?:(\d{1,2})sat[A-Za-z]?-)?\d{1,3}(?:\.\d)?[EW]'
    r'(?:-\d{1,3}(?:\.\d)?[EW])*)-(\d{2})\.(\d{2})\.(\d{4})\.zip\Z', re.I)


def ciefp_choices(rows):
    """Keep the newest dated ZIP per satellite combination, in numeric order."""
    latest = {}
    if not isinstance(rows, list):
        return []
    for row in rows:
        if not isinstance(row, dict) or row.get('type') != 'file':
            continue
        name = row.get('name') or ''
        if not isinstance(name, type('')) or len(name) > 220:
            continue
        match = _FILE.match(name)
        if not match:
            continue
        variant, count, day, month, year = match.groups()
        try:
            date = datetime.date(int(year), int(month), int(day))
        except ValueError:
            continue
        # Never pass an arbitrary URL supplied in JSON to the installer.
        url = row.get('download_url')
        expected = 'https://raw.githubusercontent.com/' + CIEFP_REPO + '/'
        if url not in (expected + 'master/' + name, expected + 'main/' + name):
            continue
        key = variant.lower()
        if key in latest and latest[key][0] >= date:
            continue
        label = variant.replace('-', ' ') + ' (' + date.isoformat() + ')'
        latest[key] = (date, int(count or 999), label, url)
    return [(v[2], v[3]) for v in sorted(latest.values(), key=lambda v: (v[1], v[2]))]


def vhannibal_plugin(descriptors):
    for plugin in descriptors:
        name = re.sub('[^a-z0-9]', '', (getattr(plugin, 'name', '') or '').lower())
        if name.startswith(('vhannibalautosetting', 'vhanibalautosetting')) and callable(plugin):
            return plugin
    return None
