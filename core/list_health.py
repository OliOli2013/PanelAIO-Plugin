# -*- coding: utf-8 -*-
"""Read-only verification of channel archives before offering installation."""
from __future__ import absolute_import, unicode_literals
import os
from collections import OrderedDict
import tempfile
import threading
import time
import tarfile
import zipfile
try:
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
    from urllib.parse import urlparse
    from queue import Queue, Empty
except ImportError:
    from urllib2 import HTTPError, Request, urlopen
    from urlparse import urlparse
    from Queue import Queue, Empty
from .archive_validator import validate

MAX_DOWNLOAD = 16 * 1024 * 1024
MAX_EXPANDED = 64 * 1024 * 1024
# A validator is not an approval by itself. A fresh same-URL 304 is required
# each time; offline sources and stale catalogue entries never surface.
_VALIDATED = OrderedDict()
_VALIDATED_LOCK = threading.Lock()
_VALIDATED_MAX = 128


def _strong_etag(value):
    if (value and 2 <= len(value) <= 512 and value.startswith('"')
            and value.endswith('"') and '\r' not in value and '\n' not in value):
        return value
    return None

class InvalidArchive(ValueError):
    """The source returned content which is not an installable archive."""


def check_archive(path, deadline=None):
    validate(path, 'auto', 12000, MAX_EXPANDED)
    found = False
    def inspect(name, data):
        base = os.path.basename(name)
        if base in ('lamedb', 'lamedb5'):
            return data.startswith(b'eDVB services /')
        if base.endswith(('.tv', '.radio')):
            return b'#SERVICE ' in data
        return False
    def read_member(handle):
        prefix = b''
        while True:
            if deadline is not None and time.time() >= deadline:
                raise IOError('verification deadline exceeded')
            block = handle.read(65536)
            if not block: break
            if len(prefix) < 2 * 1024 * 1024:
                prefix += block
        return prefix
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            # Stream every member to EOF, including CRC, without large allocations.
            for member in archive.infolist():
                if member.filename.endswith('/'): continue
                handle = archive.open(member)
                try: data = read_member(handle)
                finally: handle.close()
                found = inspect(member.filename, data) or found
    else:
        with tarfile.open(path, 'r:*') as archive:
            for member in archive:
                if member.isfile():
                    handle = archive.extractfile(member)
                    try: data = read_member(handle)
                    finally: handle.close()
                    found = inspect(member.name, data) or found
    if not found:
        raise ValueError('no Enigma2 service database or channel bouquet')
    return True

def probe(url, timeout=12, deadline=None):
    parsed = urlparse(url)
    if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username or parsed.password:
        raise InvalidArchive('invalid archive URL')
    # GitHub raw links in older manifests incur an avoidable redirect.
    download_url = url
    if parsed.hostname == 'github.com':
        parts = parsed.path.strip('/').split('/')
        if len(parts) >= 5 and parts[2] == 'raw':
            tail = parts[3:]
            if tail[:2] == ['refs', 'heads']: tail = tail[2:]
            download_url = 'https://raw.githubusercontent.com/' + '/'.join(parts[:2] + tail)
    fd, path = tempfile.mkstemp(prefix='aio-list-check-')
    response = None
    try:
        headers = {'User-Agent': 'AIO-Panel/17.0.0', 'Accept-Encoding': 'identity',
                   'Cache-Control': 'no-cache'}
        # Only reuse a strong ETag tied to the exact validated HTTPS URL.
        with _VALIDATED_LOCK:
            etag = _VALIDATED.get(download_url)
        if etag is not None:
            headers['If-None-Match'] = etag
        try:
            response = urlopen(Request(download_url, headers=headers), timeout=timeout)
        except HTTPError as error:
            try:
                if (error.code == 304 and etag is not None and error.geturl() == download_url
                        and _strong_etag(error.headers.get('ETag')) == etag
                        and (deadline is None or time.time() < deadline)):
                    with _VALIDATED_LOCK:
                        if _VALIDATED.get(download_url) == etag:
                            return True
                with _VALIDATED_LOCK:
                    _VALIDATED.pop(download_url, None)
                raise
            finally:
                error.close()
        with _VALIDATED_LOCK:
            _VALIDATED.pop(download_url, None)
        length = response.info().get('Content-Length')
        length = int(length) if length is not None else None
        if length is not None and (length <= 0 or length > MAX_DOWNLOAD):
            raise InvalidArchive('empty or oversized HTTP response')
        count = 0
        with os.fdopen(fd, 'wb') as handle:
            fd = None
            while True:
                if deadline is not None and time.time() >= deadline:
                    raise IOError('verification deadline exceeded')
                block = response.read(65536)
                if not block: break
                count += len(block)
                if count > MAX_DOWNLOAD: raise InvalidArchive('download size limit exceeded')
                handle.write(block)
        if length is not None and length != count:
            raise IOError('truncated download')
        if not count:
            raise InvalidArchive('empty archive')
        try:
            valid = check_archive(path, deadline=deadline)
            new_etag = _strong_etag(response.info().get('ETag'))
            if (valid and new_etag and download_url.startswith('https://')
                    and response.geturl() == download_url):
                with _VALIDATED_LOCK:
                    _VALIDATED[download_url] = new_etag
                    while len(_VALIDATED) > _VALIDATED_MAX:
                        _VALIDATED.popitem(last=False)
            return valid
        except (ValueError, RuntimeError, EOFError, zipfile.BadZipfile, tarfile.TarError) as error:
            raise InvalidArchive(str(error))
    finally:
        if response is not None: response.close()
        if fd is not None: os.close(fd)
        try: os.unlink(path)
        except OSError: pass

def inspect_lists(items, workers=4, budget=60, checker=None, on_available=None, on_checked=None):
    """Report each archive's health without waiting to show successful checks."""
    checker = checker or probe
    deadline = time.time() + budget
    jobs, finished = Queue(), Queue()
    urls, seen = [], set()
    for item in items:
        action = item[1]
        if action.startswith(('archive:', 's4archive:')):
            url = action.split(':', 1)[1]
            if url not in seen:
                urls.append(url)
                seen.add(url)
                jobs.put(url)

    def run():
        while time.time() < deadline:
            try:
                url = jobs.get_nowait()
            except Empty:
                return
            try:
                status = 'available' if checker(url, timeout=12, deadline=deadline) else 'invalid'
            except InvalidArchive:
                status = 'invalid'
            except Exception:
                status = 'unavailable'
            finished.put((url, status, time.time()))

    for unused in range(min(max(1, workers), len(urls))):
        thread = threading.Thread(target=run)
        thread.daemon = True
        thread.start()
    results = {}
    while len(results) < len(urls) and time.time() < deadline:
        try:
            batch = [finished.get(timeout=max(0, deadline - time.time()))]
        except Empty:
            break
        while len(batch) < 16:
            try:
                batch.append(finished.get_nowait())
            except Empty:
                break
        available, checked = [], {}
        for url, status, completed_at in batch:
            if completed_at <= deadline:
                results[url] = checked[url] = status
                if status == 'available':
                    available.append(url)
        if checked and on_checked is not None:
            on_checked(checked)
        if available and on_available is not None:
            on_available(available)
    return dict((url, results.get(url, 'unavailable')) for url in urls)


def filter_lists(items, workers=4, budget=60, checker=None):
    """Legacy fail-closed catalogue for older entry points."""
    verified = inspect_lists(items, workers=workers, budget=budget, checker=checker)
    return [item for item in items if not item[1].startswith(('archive:', 's4archive:'))
            or verified.get(item[1].split(':', 1)[1]) == 'available']
