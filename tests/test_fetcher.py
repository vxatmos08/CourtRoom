import socket
from unittest.mock import AsyncMock

import httpx
import pytest

from app import fetcher
from app.fetcher import BlockedURL, fetch_source, validate_public_url


@pytest.fixture
def public_dns(monkeypatch):
    # Content/redirect tests use an in-memory transport, never the real network.
    monkeypatch.setattr(fetcher, 'validate_public_url', AsyncMock(return_value='93.184.216.34'))


async def get(response, value='https://example.edu/paper'):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: response)) as client:
        return await fetch_source(value, client)


async def test_html_is_clean_and_has_metadata(public_dns):
    result = await get(httpx.Response(200, headers={'content-type': 'text/html'}, text='''
        <html><title>Trial results</title><nav>Menu</nav><main><p>Evidence is here.</p>
        <script>secretScript()</script><style>.red{}</style></main></html>'''))
    assert result.status == 'OK'
    assert result.text == 'Evidence is here.'
    assert result.title == 'Trial results'
    assert '<' not in result.text and 'secretScript' not in result.text


@pytest.mark.parametrize(('code', 'expected'), [(401, 'PAYWALLED'), (402, 'PAYWALLED'),
                                                   (403, 'PAYWALLED'), (404, 'UNREACHABLE'), (500, 'UNREACHABLE')])
async def test_http_failures(public_dns, code, expected):
    assert (await get(httpx.Response(code))).status == expected


async def test_soft_paywall_text_is_not_evidence(public_dns):
    result = await get(httpx.Response(200, headers={'content-type': 'text/html'},
                                     text='<main>Subscribe to read this article.</main>'))
    assert result.status == 'PAYWALLED'
    assert result.text == ''


async def test_binary_is_not_text(public_dns):
    assert (await get(httpx.Response(200, headers={'content-type': 'image/png'}, content=b'PNG'))).status == 'NON_TEXT'


async def test_invalid_pdf_is_handled(public_dns):
    result = await get(httpx.Response(200, headers={'content-type': 'application/pdf'}, content=b'not a PDF'))
    assert result.status == 'NON_TEXT'


def text_pdf():
    stream = b'BT /F1 12 Tf 72 720 Td (Research evidence is available.) Tj ET'
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream']
    data = b'%PDF-1.4\n'
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += str(number).encode() + b' 0 obj\n' + obj + b'\nendobj\n'
    start = len(data)
    data += b'xref\n0 6\n0000000000 65535 f \n'
    for offset in offsets[1:]:
        data += f'{offset:010} 00000 n \n'.encode()
    return data + f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF'.encode()


async def test_pdf_text_is_extracted(public_dns):
    result = await get(httpx.Response(200, headers={'content-type': 'application/pdf'}, content=text_pdf()))
    assert result.status == 'OK'
    assert 'Research evidence is available.' in result.text


async def test_download_limit(public_dns, monkeypatch):
    monkeypatch.setattr(fetcher, 'MAX_BYTES', 8)
    result = await get(httpx.Response(200, headers={'content-type': 'text/plain'}, content=b'x' * 9))
    assert result.status == 'TOO_LARGE'


async def test_redirect_is_revalidated(monkeypatch):
    validator = AsyncMock(side_effect=['93.184.216.34', BlockedURL('Private address blocked.')])
    monkeypatch.setattr(fetcher, 'validate_public_url', validator)
    result = await get(httpx.Response(302, headers={'location': 'http://127.0.0.1/secret'}))
    assert result.status == 'BLOCKED'
    assert validator.await_count == 2


@pytest.mark.parametrize('value', ['file:///etc/passwd', 'http://user:pass@example.com',
                                  'https://example.com:9999', 'https://localhost/test'])
async def test_unsafe_urls_are_blocked(value):
    async with httpx.AsyncClient() as client:
        assert (await fetch_source(value, client)).status == 'BLOCKED'


@pytest.mark.parametrize('address', ['127.0.0.1', '10.0.0.2', '169.254.169.254', '::1', '192.168.1.1'])
async def test_dns_cannot_resolve_to_private_ip(monkeypatch, address):
    loop = __import__('asyncio').get_running_loop()
    monkeypatch.setattr(loop, 'getaddrinfo', AsyncMock(return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443))]))
    with pytest.raises(BlockedURL):
        await validate_public_url('https://example.edu/paper')


async def test_timeout_is_unreachable(public_dns):
    def fail(request):
        raise httpx.ReadTimeout('timed out')
    async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as client:
        assert (await fetch_source('https://example.edu', client)).status == 'UNREACHABLE'


async def test_bare_doi_resolves_to_doi_org(public_dns):
    seen = []
    def respond(request):
        seen.append((str(request.url), request.headers['host'], request.extensions['sni_hostname']))
        return httpx.Response(200, headers={'content-type': 'text/plain'}, text='Readable research text.')
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await fetch_source('10.1234/example', client)
    assert result.status == 'OK'
    assert seen == [('https://93.184.216.34/10.1234/example', 'doi.org', 'doi.org')]
