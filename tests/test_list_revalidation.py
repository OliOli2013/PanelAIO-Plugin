# coding: utf-8
"""Only a fresh same-URL 304 for a strong verified ETag may skip archive bytes."""
from __future__ import print_function
import io
import zipfile
from test_dashboard import setup

setup()
from Plugins.SystemPlugins.PanelAIO.core import list_health as health

buffer = io.BytesIO()
with zipfile.ZipFile(buffer, 'w') as archive:
    archive.writestr('userbouquet.aio.tv', b'#NAME AIO\n#SERVICE 1:0:1:0')
VALID = buffer.getvalue()
URL = 'https://example.test/aio.zip'
ELSEWHERE = 'https://example.test/moved.zip'

class Response(io.BytesIO):
    def __init__(self, data, etag, final):
        io.BytesIO.__init__(self, data)
        self.headers = {'Content-Length': str(len(data)), 'ETag': etag}
        self.final = final
    def info(self):
        return self.headers
    def geturl(self):
        return self.final

requests = []
responses = []
original = health.urlopen

def open_request(request, timeout):
    requests.append(dict((k.lower(), v) for k, v in request.header_items()))
    return_or_raise = responses.pop(0)
    if isinstance(return_or_raise, Exception):
        raise return_or_raise
    return return_or_raise

def not_modified(final, etag):
    return health.HTTPError(final, 304, 'Not Modified', {'ETag': etag}, io.BytesIO())

def expect_failure(kind, url=URL):
    try:
        health.probe(url)
    except kind:
        return
    raise AssertionError('unverified archive accepted')

try:
    health.urlopen = open_request
    responses.append(Response(VALID, '"one"', URL))
    assert health.probe(URL)
    assert 'if-none-match' not in requests[-1]
    responses.append(not_modified(URL, '"one"'))
    assert health.probe(URL)
    assert requests[-1]['if-none-match'] == '"one"'
    responses.append(not_modified(ELSEWHERE, '"one"'))
    expect_failure(health.HTTPError)
    responses.append(not_modified(URL, '"one"'))
    expect_failure(health.HTTPError)
    assert 'if-none-match' not in requests[-1]

    responses.append(Response(VALID, '"one"', URL))
    assert health.probe(URL)
    responses.append(Response(b'broken', '"two"', URL))
    expect_failure(health.InvalidArchive)
    responses.append(not_modified(URL, '"one"'))
    expect_failure(health.HTTPError)
    assert 'if-none-match' not in requests[-1]
    responses.append(Response(VALID, 'W/"weak"', URL))
    assert health.probe(URL)
    responses.append(not_modified(URL, 'W/"weak"'))
    expect_failure(health.HTTPError)
    assert 'if-none-match' not in requests[-1]
finally:
    health.urlopen = original
print('OK: fresh 304 only; corrupt replacement, redirect and weak validators rejected')
