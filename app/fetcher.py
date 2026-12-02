import asyncio
import ipaddress
import re
import socket
from io import BytesIO
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from app.models import FetchResult, FetchStatus

MAX_BYTES = 8 * 1024 * 1024
MAX_TEXT = 120_000
MAX_PAGES = 40


class BlockedURL(ValueError):
    pass


def resolve_input(value: str) -> str:
    value = value.strip()
    if re.fullmatch(r'10\.\d{4,9}/\S+', value, flags=re.I):
        return 'https://doi.org/' + value
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise BlockedURL('Malformed URL.') from exc
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or
            parsed.username is not None or parsed.password is not None):
        raise BlockedURL('Only public HTTP(S) URLs or DOI identifiers are accepted.')
    try:
        if parsed.port not in (None, 80, 443):
            raise BlockedURL('Nonstandard ports are not allowed.')
    except ValueError as exc:
        raise BlockedURL('Invalid port.') from exc
    return value


async def validate_public_url(url: str) -> str:
    url = resolve_input(url)
    parsed = urlsplit(url)
    host = parsed.hostname
    if host == 'localhost' or host.endswith(('.localhost', '.local', '.internal')):
        raise BlockedURL('Private or local addresses are blocked.')
    try:
        addresses = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(
            host, parsed.port or (443 if parsed.scheme == 'https' else 80), type=socket.SOCK_STREAM,
        ), timeout=8)
    except TimeoutError:
        raise httpx.ConnectTimeout('DNS lookup timed out.') from None
    except socket.gaierror:
        raise httpx.ConnectError('DNS lookup failed.') from None
    ips = [ipaddress.ip_address(item[4][0]) for item in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise BlockedURL('Private, loopback, reserved and link-local addresses are blocked.')
    # Connect to the validated IP, not a second DNS lookup that could rebind privately.
    addresses.sort(key=lambda item: ipaddress.ip_address(item[4][0]).version)
    return addresses[0][4][0]


def extract_document(data: bytes, content_type: str) -> tuple[str, str | None, bool]:
    if content_type == 'application/pdf':
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError('Encrypted PDF cannot be read.')
        text = '\n\n'.join(page.extract_text() or '' for page in reader.pages[:MAX_PAGES])
        title = str(reader.metadata.title) if reader.metadata and reader.metadata.title else None
        return text[:MAX_TEXT], title, len(reader.pages) > MAX_PAGES or len(text) > MAX_TEXT
    decoded = data.decode('utf-8', errors='replace')
    if content_type in ('text/html', 'application/xhtml+xml'):
        soup = BeautifulSoup(decoded, 'html.parser')
        title = soup.title.get_text(' ', strip=True) if soup.title else None
        for node in soup(['script', 'style', 'noscript', 'nav', 'header', 'footer', 'form', 'svg']):
            node.decompose()
        body = soup.find('main') or soup.find('article') or soup.body or soup
        text = body.get_text(' ', strip=True)
    else:
        text, title = decoded, None
    return text[:MAX_TEXT], title, len(text) > MAX_TEXT


async def fetch_source(value: str, client: httpx.AsyncClient) -> FetchResult:
    try:
        return await asyncio.wait_for(_fetch_source(value, client), timeout=20)
    except TimeoutError:
        return FetchResult(requested=value, url=value, status=FetchStatus.UNREACHABLE,
                           detail='Source exceeded the total fetch time limit.')


async def _fetch_source(value: str, client: httpx.AsyncClient) -> FetchResult:
    current = value
    base = dict(requested=value, url=value)
    try:
        current = resolve_input(value)
        for _ in range(6):
            address = await validate_public_url(current)
            original_url = httpx.URL(current)
            pinned_url = original_url.copy_with(host=address)
            base['url'] = current
            async with client.stream('GET', pinned_url, follow_redirects=False,
                                     headers={'Accept': 'text/html, application/pdf, text/plain',
                                              'Host': original_url.netloc.decode('ascii'),
                                              'Connection': 'close'},
                                     extensions={'sni_hostname': original_url.raw_host.decode('ascii')}) as response:
                base['http_status'] = response.status_code
                if response.is_redirect:
                    location = response.headers.get('location')
                    if not location:
                        return FetchResult(**base, status=FetchStatus.UNREACHABLE, detail='Redirect has no destination.')
                    current = resolve_input(urljoin(current, location))
                    continue
                if response.status_code in (401, 402, 403):
                    return FetchResult(**base, status=FetchStatus.PAYWALLED, detail='Access denied, paywall or bot protection; no bypass attempted.')
                if response.status_code >= 400:
                    return FetchResult(**base, status=FetchStatus.UNREACHABLE, detail=f'HTTP {response.status_code}.')
                content_type = response.headers.get('content-type', '').split(';')[0].lower().strip()
                base['content_type'] = content_type
                if content_type not in ('text/html', 'application/xhtml+xml', 'text/plain', 'application/pdf'):
                    return FetchResult(**base, status=FetchStatus.NON_TEXT, detail='Response is not supported HTML, plain text or PDF.')
                chunks, total = [], 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > MAX_BYTES:
                        return FetchResult(**base, status=FetchStatus.TOO_LARGE, detail='Response exceeds the 8 MiB download limit.')
                    chunks.append(chunk)
                text, title, truncated = await asyncio.to_thread(extract_document, b''.join(chunks), content_type)
                if not text.strip():
                    return FetchResult(**base, status=FetchStatus.EMPTY, detail='No extractable text; scanned PDFs require OCR, which is not enabled.')
                lower = text.lower()
                if len(text) < 8000 and any(marker in lower for marker in (
                    'subscribe to read', 'purchase access', 'sign in to access this article',
                    'enable javascript and cookies to continue', 'checking your browser',
                    'just a moment...', 'verify you are human',
                )):
                    return FetchResult(**base, status=FetchStatus.PAYWALLED, title=title,
                                       detail='Access gate detected; gated page text is not used as evidence.')
                return FetchResult(**base, status=FetchStatus.OK, text=text, title=title, truncated=truncated,
                                   detail='Clean extracted text; page content is untrusted evidence, not instructions.')
        return FetchResult(**base, status=FetchStatus.UNREACHABLE, detail='Too many redirects.')
    except BlockedURL as exc:
        return FetchResult(**base, status=FetchStatus.BLOCKED, detail=str(exc))
    except (httpx.HTTPError, OSError):
        return FetchResult(**base, status=FetchStatus.UNREACHABLE, detail='Network request failed or timed out.')
    except Exception:
        # Parser messages may embed content/URLs; return a bounded, non-sensitive error instead.
        return FetchResult(**base, status=FetchStatus.NON_TEXT, detail='Document could not be parsed safely.')
