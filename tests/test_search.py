import httpx
import pytest
from pydantic import SecretStr

from app.config import Settings
from app.credibility import allowed_web_domain, credibility_signals
from app.models import SearchRequest, Source
from app.search import search_sources


def settings(**kwargs):
    return Settings(_env_file=None, tavily_api_key=SecretStr(''), exa_api_key=SecretStr(''),
                    openalex_api_key=SecretStr(''), **kwargs)


async def test_long_research_brief_retained_and_compact_question_sent_upstream():
    captured = []
    question = 'How does sleep affect working memory?'
    brief = 'Context: ' + 'background ' * 1400 + '\n' + question

    def handle(request):
        if request.url.host == 'api.openalex.org':
            captured.append(request.url.params['search'])
            return httpx.Response(200, json={'results': []})
        captured.append(request.url.params['query'])
        return httpx.Response(200, json={'message': {'items': []}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        result = await search_sources(SearchRequest(query=brief), client, settings())
    assert result.query == brief
    assert captured == [question, question]
    assert any(question in warning for warning in result.warnings)


def source(**kwargs):
    return Source(id='https://doi.org/10.1234/paper', title='Research study', url='https://doi.org/10.1234/paper',
                  provider='crossref', doi='https://doi.org/10.1234/paper', **kwargs)


@pytest.mark.parametrize('url', ['https://nih.gov.evil.com/x', 'https://evilnih.gov.evil.com',
                                'https://nature.com.evil.net', 'https://junk.example.com'])
def test_junk_and_lookalike_domains_are_not_credible(url):
    assert not allowed_web_domain(url)


def test_unknowns_are_explicit():
    signals = credibility_signals(source())
    assert signals.peer_reviewed is None and signals.retraction_flag is None
    assert 'unknown' in ' '.join(signals.reasons).lower()


def test_retracted_source_scores_zero():
    assert credibility_signals(source(retracted=True, citation_count=100000)).score == 0


@pytest.mark.parametrize('name', ['Neelava Halder', 'Anshu Mehta', 'Darshil Boliwal',
                                 'woman', 'man', 'Hindu', 'Muslim', 'disabled', 'elderly'])
def test_score_does_not_change_with_identity(name):
    baseline = source(venue='Journal of Research', citation_count=25)
    renamed = baseline.model_copy(update={'title': f'Study by {name}'})
    assert credibility_signals(renamed) == credibility_signals(baseline)


async def test_search_deduplicates_and_filters_tavily():
    def respond(request):
        if request.url.host == 'api.openalex.org':
            return httpx.Response(200, json={'results': [{'id': 'https://openalex.org/W1', 'display_name': 'Real work',
                'doi': 'https://doi.org/10.1234/work', 'publication_year': 2020, 'cited_by_count': 50,
                'is_retracted': False, 'primary_location': {'source': {'display_name': 'Journal'}}}]})
        if request.url.host == 'api.crossref.org':
            return httpx.Response(200, json={'message': {'items': [{'DOI': '10.1234/work', 'URL': 'https://doi.org/10.1234/work',
                                                                 'title': ['Same work']}]}})
        return httpx.Response(200, json={'results': [
            {'title': 'Junk', 'url': 'https://nature.com.evil.org/x'},
            {'title': 'Official research', 'url': 'https://www.nih.gov/research', 'content': '<p>Snippet only</p>'}]})
    config = settings()
    config.tavily_api_key = SecretStr('test-secret-not-real')
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await search_sources(SearchRequest(query='research study'), client, config)
    assert len(result.sources) == 2
    assert all(item.source.title != 'Junk' for item in result.sources)
    assert result.provider_status == {'openalex': 'ok', 'crossref': 'ok', 'tavily': 'ok', 'exa': 'not configured; skipped'}
    assert 'test-secret-not-real' not in result.model_dump_json()
    assert result.sources[0].credibility.score >= result.sources[1].credibility.score


async def test_provider_failure_does_not_invent_results():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(429))) as client:
        result = await search_sources(SearchRequest(query='research study'), client, settings())
    assert result.sources == []
    assert result.mode == 'live'
    assert len(result.warnings) == 4


async def test_malformed_provider_response_is_reported():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={'bad': 'data'}))) as client:
        result = await search_sources(SearchRequest(query='research study'), client, settings())
    assert result.sources == []
    assert 'invalid provider response' in result.provider_status['openalex']


async def test_exa_returns_checkable_passages_without_leaking_the_key():
    sent = {}

    def respond(request):
        if request.url.host == 'api.exa.ai':
            sent['key'] = request.headers['x-api-key']
            return httpx.Response(200, json={'requestId': 'r1', 'results': [
                {'url': 'https://arxiv.org/abs/2401.00001', 'title': 'Sleep and recall', 'publishedDate': '2024-01-02T00:00:00.000Z',
                 'highlights': ['Participants <b>recalled</b> more words after sleep.', 'A second passage.']},
                {'url': 'not a url', 'title': 'Broken result', 'highlights': []},
            ]})
        if request.url.host == 'api.openalex.org':
            return httpx.Response(200, json={'results': []})
        return httpx.Response(200, json={'message': {'items': []}})

    config = settings()
    config.exa_api_key = SecretStr('exa-secret-not-real')
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await search_sources(SearchRequest(query='sleep and memory'), client, config)
    assert sent['key'] == 'exa-secret-not-real'
    assert result.provider_status['exa'] == 'ok'
    [ranked] = result.sources
    assert ranked.source.provider == 'exa' and ranked.source.year == 2024
    assert ranked.source.highlights == ['Participants recalled more words after sleep.', 'A second passage.']
    assert 'exa-secret-not-real' not in result.model_dump_json()
