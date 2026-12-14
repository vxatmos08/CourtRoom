import asyncio
import re
from typing import Any

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, ValidationError

from app.config import Settings
from app.credibility import WEB_DOMAINS, allowed_web_domain, credibility_signals
from app.models import RankedSource, SearchRequest, SearchResponse, Source


class Venue(BaseModel):
    display_name: str | None = None
    host_organization_name: str | None = None


class Location(BaseModel):
    landing_page_url: str | None = None
    source: Venue | None = None


class OpenAlexWork(BaseModel):
    id: str
    display_name: str
    doi: str | None = None
    publication_year: int | None = None
    cited_by_count: int | None = Field(default=None, ge=0)
    is_retracted: bool | None = None
    type: str | None = None
    primary_location: Location | None = None


class OpenAlexResponse(BaseModel):
    results: list[OpenAlexWork]


class DateParts(BaseModel):
    date_parts: list[list[int]] = Field(default_factory=list, alias='date-parts')


class CrossrefWork(BaseModel):
    DOI: str
    URL: str
    title: list[str] = Field(default_factory=list)
    publisher: str | None = None
    container_title: list[str] = Field(default_factory=list, alias='container-title')
    published: DateParts | None = None
    citation_count: int | None = Field(default=None, alias='is-referenced-by-count', ge=0)
    type: str | None = None


class CrossrefMessage(BaseModel):
    items: list[CrossrefWork]


class CrossrefResponse(BaseModel):
    message: CrossrefMessage


class TavilyWork(BaseModel):
    title: str
    url: str
    content: str = ''


class TavilyResponse(BaseModel):
    results: list[TavilyWork]


class ExaResult(BaseModel):
    url: str
    title: str | None = None
    author: str | None = None
    publishedDate: str | None = None
    highlights: list[str] = Field(default_factory=list)


class ExaResponse(BaseModel):
    results: list[ExaResult]


def plain(value: str | None, limit: int = 2000) -> str | None:
    return BeautifulSoup(value, 'html.parser').get_text(' ', strip=True)[:limit] if value else None


def provider_query(question: str) -> str:
    """Select an explicit question or opening line for long research briefs."""
    compact = ' '.join(question.split())
    if len(compact) <= 360:
        return compact
    lines = re.split(r'(?<=[.!?])\s+|\n+', question)
    explicit = next((line.strip() for line in lines if line.strip().endswith('?')
                     and 3 <= len(line.strip()) <= 360), None)
    if explicit:
        return ' '.join(explicit.split())
    first_line = next((line.strip() for line in lines if line.strip()), compact)
    if len(first_line) < 12:
        first_line = compact
    excerpt = ' '.join(first_line.split())[:360]
    if len(first_line) > 360 and ' ' in excerpt:
        return excerpt.rsplit(' ', 1)[0]
    return excerpt


async def search_sources(request: SearchRequest, client: httpx.AsyncClient, settings: Settings) -> SearchResponse:
    query = provider_query(request.query)
    async def openalex() -> list[Source]:
        params: dict[str, Any] = {'search': query, 'per-page': request.limit,
                                  'mailto': settings.research_contact_email}
        if settings.openalex_api_key.get_secret_value():
            params['api_key'] = settings.openalex_api_key.get_secret_value()
        response = await client.get('https://api.openalex.org/works', params=params)
        response.raise_for_status()
        works = OpenAlexResponse.model_validate(response.json()).results
        sources = []
        for work in works:
            location = work.primary_location
            venue = location.source if location else None
            sources.append(Source(
                id=work.id, title=plain(work.display_name) or 'Untitled work',
                url=work.doi or (location.landing_page_url if location else None) or work.id,
                provider='openalex', doi=work.doi, year=work.publication_year,
                citation_count=work.cited_by_count, retracted=work.is_retracted,
                venue=plain(venue.display_name) if venue else None,
                publisher=plain(venue.host_organization_name) if venue else None,
                work_type=work.type,
            ))
        return sources

    async def crossref() -> list[Source]:
        response = await client.get('https://api.crossref.org/works', params={
            'query': query, 'rows': request.limit, 'mailto': settings.research_contact_email,
        })
        response.raise_for_status()
        works = CrossrefResponse.model_validate(response.json()).message.items
        sources = []
        for work in works:
            dates = work.published.date_parts if work.published else []
            sources.append(Source(
                id='https://doi.org/' + work.DOI, title=plain(' '.join(work.title)) or 'Untitled work',
                url='https://doi.org/' + work.DOI, doi='https://doi.org/' + work.DOI, provider='crossref',
                publisher=plain(work.publisher), venue=plain(' '.join(work.container_title)),
                year=dates[0][0] if dates and dates[0] else None,
                citation_count=work.citation_count, work_type=work.type,
            ))
        return sources

    async def tavily() -> list[Source]:
        response = await client.post('https://api.tavily.com/search', headers={
            'Authorization': 'Bearer ' + settings.tavily_api_key.get_secret_value(),
        }, json={'query': query, 'max_results': min(request.limit, 10), 'search_depth': 'basic',
                 'include_domains': list(WEB_DOMAINS), 'include_answer': False, 'include_raw_content': False})
        response.raise_for_status()
        works = TavilyResponse.model_validate(response.json()).results
        return [Source(id=work.url, title=plain(work.title) or 'Untitled page', url=work.url,
                       provider='tavily', snippet=plain(work.content, 5000) or '')
                for work in works if allowed_web_domain(work.url)]

    async def exa() -> list[Source]:
        # Exa finds passages; CourtRoom still fetches the page and checks any quote in code.
        response = await client.post('https://api.exa.ai/search', headers={
            'x-api-key': settings.exa_api_key.get_secret_value(),
        }, json={'query': query, 'type': 'auto', 'category': 'publication', 'numResults': min(request.limit, 10),
                 'contents': {'highlights': {'query': query, 'maxCharacters': 1200}}})
        response.raise_for_status()
        sources = []
        for work in ExaResponse.model_validate(response.json()).results:
            year = (work.publishedDate or '')[:4]
            passages = [text for text in (plain(item, 2000) for item in work.highlights[:3]) if text]
            try:
                sources.append(Source(id=work.url, title=plain(work.title) or 'Untitled page', url=work.url,
                                      provider='exa', year=int(year) if year.isdigit() and 1500 <= int(year) <= 2200 else None,
                                      snippet=' … '.join(passages)[:5000], highlights=passages))
            except ValidationError:
                continue  # one malformed result is dropped, not the whole batch
        return sources

    async def run(name: str, operation):
        try:
            sources = await operation()
            return name, sources, 'ok'
        except httpx.HTTPStatusError as exc:
            return name, [], f'HTTP {exc.response.status_code}; no results substituted'
        except (ValidationError, ValueError, TypeError, KeyError):
            return name, [], 'invalid provider response; no results substituted'
        except httpx.HTTPError:
            return name, [], 'network error or timeout; no results substituted'

    operations = [run('openalex', openalex), run('crossref', crossref)]
    status = {}
    for name, operation, key in (('exa', exa, settings.exa_api_key), ('tavily', tavily, settings.tavily_api_key)):
        if key.get_secret_value():
            operations.append(run(name, operation))
        else:
            status[name] = 'not configured; skipped'
    combined = []
    for name, sources, result in await asyncio.gather(*operations):
        status[name] = result
        combined.extend(sources)
    unique = {}
    for source in combined:
        key = (source.doi or str(source.url)).lower().rstrip('/').replace('http://doi.org/', 'https://doi.org/')
        if key not in unique:
            unique[key] = RankedSource(source=source, credibility=credibility_signals(source))
    ranked = sorted(unique.values(), key=lambda item: item.credibility.score, reverse=True)
    warnings = [f'{name}: {state}' for name, state in status.items() if state != 'ok']
    if len(' '.join(request.query.split())) > 360:
        warnings.append(f'Long brief searched with this excerpt: {query}')
    return SearchResponse(query=request.query, sources=ranked[:request.limit], provider_status=status,
                          warnings=warnings)
