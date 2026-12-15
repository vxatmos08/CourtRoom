"""CourtListener REST v4: citation lookup, clusters and opinion text."""
import asyncio
import re
import time
import warnings
from collections import OrderedDict
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from app.models import FetchResult, FetchStatus

BASE = 'https://www.courtlistener.com'
API = BASE + '/api/rest/v4'
OPINION_FIELDS = 'id,type,html_with_citations,html,html_lawbox,html_columbia,xml_harvard,plain_text'
CLUSTER_FIELDS = 'id,case_name,case_name_full,case_name_short,date_filed,absolute_url,citations,sub_opinions'
TEXT_FIELDS = ('html_with_citations', 'html', 'html_lawbox', 'html_columbia', 'xml_harvard', 'plain_text')
MAX_OPINION_CHARS = 600_000
MAX_SUB_OPINIONS = 4
REQUEST_SECONDS = 20  # the HTTP client's read timeout: one request can take this long
MAX_WAIT = 30  # seconds we will wait out a CourtListener rate limit before giving up on one request


class CourtListenerError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def markup_to_text(markup: str) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', XMLParsedAsHTMLWarning)  # xml_harvard is read as markup on purpose
        text = BeautifulSoup(markup, 'html.parser').get_text('\n')
    text = re.sub(r'[ \t ]+', ' ', text)
    return re.sub(r'\s*\n\s*(?:\n\s*)+', '\n\n', text).strip()


def opinion_body(opinion: dict) -> str:
    for field in TEXT_FIELDS:
        value = opinion.get(field) or ''
        if value.strip():
            return value.strip() if field == 'plain_text' else markup_to_text(value)
    return ''


def retry_after(response: httpx.Response) -> float | None:
    """Seconds until CourtListener accepts requests again: from Retry-After, wait_until, or its message text."""
    header = response.headers.get('retry-after', '').strip()
    if header.isdigit():
        return float(header)
    try:
        body = response.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    try:
        until = datetime.fromisoformat(str(body['wait_until']).replace('Z', '+00:00'))
        return max(0.0, (until - datetime.now(timezone.utc)).total_seconds())
    except (KeyError, ValueError, TypeError):
        pass
    found = re.search(r'available in (\d+) seconds?', str(body.get('detail', '')))
    return float(found.group(1)) if found else None


def opinion_id(reference) -> int | None:
    if isinstance(reference, int):
        return reference
    match = re.search(r'/opinions/(\d+)/?$', str(reference))
    return int(match.group(1)) if match else None


class CourtListener:
    def __init__(self, client: httpx.AsyncClient, token: str):
        self.client = client
        self.token = token.strip()
        self._texts: OrderedDict[int, str] = OrderedDict()
        self._limit = asyncio.Semaphore(1)  # one request at a time: CourtListener throttles bursts

    @property
    def configured(self) -> bool:
        return bool(self.token)

    @property
    def headers(self) -> dict:
        return {'Authorization': f'Token {self.token}'}

    async def _request(self, method: str, url: str, deadline: float | None = None, **kwargs) -> httpx.Response:
        """One request, waiting out a short rate limit once. `deadline` (time.monotonic) keeps the whole call inside a
        serverless request: past it, we report the rate limit instead of waiting."""
        if not self.configured:
            raise CourtListenerError('CourtListener is not configured: set COURTLISTENER_API_TOKEN.', 503)
        for attempt in range(2):
            if deadline is not None and time.monotonic() > deadline - REQUEST_SECONDS:
                break
            try:
                async with self._limit:
                    response = await self.client.request(method, url, headers=self.headers, **kwargs)
            except httpx.HTTPError:
                raise CourtListenerError('CourtListener could not be reached. Try again in a minute.') from None
            if response.status_code in (401, 403):
                raise CourtListenerError('CourtListener rejected the API token.', 502)
            if response.status_code != 429:
                return response
            wait = retry_after(response)
            if attempt == 1 or wait is None or wait > MAX_WAIT or (
                    deadline is not None and time.monotonic() + wait + REQUEST_SECONDS > deadline):
                break
            await asyncio.sleep(wait + 0.5)
        raise CourtListenerError('CourtListener rate limit reached; try again in a minute.', 429)

    async def lookup(self, text: str, deadline: float | None = None) -> list[dict]:
        response = await self._request('POST', API + '/citation-lookup/', deadline, data={'text': text})
        if response.status_code != 200:
            raise CourtListenerError(f'CourtListener citation lookup returned HTTP {response.status_code}.')
        try:
            data = response.json()
        except ValueError:
            raise CourtListenerError('CourtListener returned an unreadable lookup response.') from None
        if not isinstance(data, list):
            raise CourtListenerError('CourtListener returned an unexpected lookup response.')
        return [item for item in data if isinstance(item, dict)]

    async def cluster(self, cluster_id: int) -> dict:
        response = await self._request('GET', f'{API}/clusters/{cluster_id}/', params={'fields': CLUSTER_FIELDS})
        if response.status_code == 404:
            raise CourtListenerError('No CourtListener case has that id.', 404)
        if response.status_code != 200:
            raise CourtListenerError(f'CourtListener case lookup returned HTTP {response.status_code}.')
        return response.json()

    async def opinion(self, opinion: int, deadline: float | None = None) -> str:
        """Plain text of one opinion (lead, concurrence or dissent). Raises CourtListenerError when throttled."""
        if opinion in self._texts:
            self._texts.move_to_end(opinion)
            return self._texts[opinion]
        response = await self._request('GET', f'{API}/opinions/{opinion}/', deadline, params={'fields': OPINION_FIELDS})
        if response.status_code != 200:
            raise CourtListenerError(f'CourtListener returned HTTP {response.status_code} for the opinion text.')
        text = opinion_body(response.json())[:MAX_OPINION_CHARS]
        self._texts[opinion] = text
        while len(self._texts) > 60:
            self._texts.popitem(last=False)
        return text

    async def opinion_text(self, cluster: dict) -> FetchResult:
        """The lead opinion of a case, as a FetchResult for the verifier."""
        page = BASE + (cluster.get('absolute_url') or f"/opinion/{cluster.get('id')}/")
        ids = opinion_ids(cluster)
        if not ids:
            return FetchResult(requested=page, url=page, status=FetchStatus.EMPTY,
                               detail='CourtListener lists no opinion text for this case.')
        try:
            text = await self.opinion(ids[0])
        except CourtListenerError as exc:
            return FetchResult(requested=page, url=page, status=FetchStatus.UNREACHABLE, detail=str(exc))
        return FetchResult(requested=page, url=page, status=FetchStatus.OK if text else FetchStatus.EMPTY, text=text,
                           title=cluster.get('case_name'), content_type='text/plain', truncated=len(ids) > 1,
                           detail='Lead opinion from CourtListener.' if text else 'CourtListener holds no text for this opinion yet.')


def opinion_ids(cluster: dict) -> list[int]:
    return [item for item in (opinion_id(ref) for ref in cluster.get('sub_opinions') or []) if item][:MAX_SUB_OPINIONS]
