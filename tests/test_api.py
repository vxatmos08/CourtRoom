import base64

import httpx
import pytest

from app.courtlistener import CourtListener
from app.main import app, recent


@pytest.fixture
async def client():
    recent.clear()
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            yield client


async def test_health_and_openapi_without_secret_values(client):
    response = await client.get('/api/health')
    assert response.status_code == 200
    assert set(response.json()) == {'status', 'courtlistener_configured', 'review_available', 'llm_provider', 'hosted_demo'}
    schema = (await client.get('/openapi.json')).json()
    for endpoint in ('check', 'quotes', 'extract', 'sample', 'argue'):
        assert '/api/briefs/' + endpoint in schema['paths']
    assert 'search_sources' not in str(schema['paths'])


async def test_input_validation(client):
    assert (await client.post('/api/briefs/check', json={'text': 'short'})).status_code == 422
    assert (await client.post('/api/briefs/check', json={'text': 'x' * 64_001})).status_code == 422
    assert (await client.post('/api/briefs/check', json={'text': 'A valid brief text.', 'extra': 1})).status_code == 422
    assert (await client.post('/api/briefs/argue', json={'proposition': 'short', 'citation': '1 U.S. 1',
                                                         'cluster_id': 1})).status_code == 422


async def test_check_without_token_says_how_to_configure(client):
    app.state.courtlistener = CourtListener(app.state.courtlistener.client, '')
    response = await client.post('/api/briefs/check', json={'text': 'See Marbury v. Madison, 5 U.S. 137 (1803).'})
    assert response.status_code == 503
    assert 'COURTLISTENER_API_TOKEN' in response.json()['detail']


async def test_extract_returns_text_and_rejects_unknown_types(client):
    ok = await client.post('/api/briefs/extract', json={'filename': 'brief.txt',
                                                        'content_base64': base64.b64encode(b'See 5 U.S. 137.').decode()})
    assert ok.status_code == 200 and ok.json()['text'] == 'See 5 U.S. 137.'
    bad = await client.post('/api/briefs/extract', json={'filename': 'brief.exe', 'content_base64': 'AAAA'})
    assert bad.status_code == 422 and '.pdf' in bad.json()['detail']


async def test_review_without_model_key_is_refused_plainly(client):
    app.state.adapter.settings.deepseek_api_key = app.state.adapter.settings.openai_api_key = \
        type(app.state.adapter.settings.deepseek_api_key)('')
    citation = (await client.get('/api/briefs/sample')).json()['citations'][0]
    response = await client.post('/api/briefs/argue', json={'citation': citation})
    assert response.status_code == 503 and 'model key' in response.json()['detail']


async def test_sample_is_a_recorded_report(client):
    response = await client.get('/api/briefs/sample')
    assert response.status_code in (200, 404)
    if response.status_code == 200:
        report = response.json()
        assert report['origin'] == 'sample' and report['note'] and report['citations']


async def test_home_explains_the_product_and_hands_off_to_the_workspace(client):
    home = await client.get('/')
    assert home.status_code == 200
    assert 'href="/app#sample"' in home.text and 'CourtListener' in home.text
    workspace = await client.get('/app')
    assert workspace.status_code == 200
    assert 'id="brief-text"' in workspace.text and 'id="brief-file"' in workspace.text


async def test_pages_send_security_headers(client):
    response = await client.get('/app')
    assert "frame-ancestors 'none'" in response.headers['content-security-policy']
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert 'content-security-policy' not in (await client.get('/docs')).headers


async def test_validation_errors_do_not_echo_the_input(client):
    response = await client.post('/api/briefs/extract', json={'filename': 'a.txt', 'content_base64': 'A' * 4_200_004})
    assert response.status_code == 422 and response.json() == {'detail': 'Files can be up to 3 MB.'}
    response = await client.post('/api/briefs/check', json={'text': 'short', 'extra': 'x' * 1000})
    assert response.status_code == 422 and 'x' * 50 not in response.text


async def test_lone_surrogates_are_dropped_not_a_server_error(client):
    body = '{"filename": "brief\\ud800.txt", "content_base64": "aGVsbG8gd29ybGQ="}'
    response = await client.post('/api/briefs/extract', content=body, headers={'content-type': 'application/json'})
    assert response.status_code == 200 and response.json()['filename'] == 'brief.txt'


async def test_one_visitor_cannot_spend_the_whole_quota(client):
    codes = [(await client.post('/api/briefs/check', json={'text': 'x'})).status_code for _ in range(5)]
    assert codes[:4] == [422] * 4 and codes[4] == 429


async def test_quotes_needs_a_pending_quotation_and_caps_opinions(client):
    citation = {'id': 'C1', 'citation': '1 U.S. 1', 'start': 0, 'end': 8, 'proposition': '', 'lookup': 'FOUND',
                'case': {'cluster_id': 1, 'case_name': 'A v. B', 'url': 'https://www.courtlistener.com/x/'},
                'name_check': {'verdict': 'MATCH'}, 'year_check': {'verdict': 'MATCH'}, 'verdict': 'CHECKS OUT'}
    assert (await client.post('/api/briefs/quotes', json={'citation': citation})).status_code == 422
    citation['pending_quotes'] = ['a quotation that is long enough']
    citation['case']['opinion_ids'] = list(range(1, 50))
    assert (await client.post('/api/briefs/quotes', json={'citation': citation})).status_code == 422


async def test_a_citation_edited_after_the_check_is_refused(client):
    citation = (await client.get('/api/briefs/sample')).json()['citations'][1]  # C2: a misquotation
    assert citation['seal'] and citation['verdict'] == 'PROBLEM'
    untouched = await client.post('/api/briefs/quotes', json={'citation': citation})
    assert untouched.status_code == 422 and 'no quotations waiting' in untouched.json()['detail']
    for change in ({'verdict': 'CHECKS OUT'}, {'pending_quotes': ['a quotation that was never in the brief']},
                   {'case': {**citation['case'], 'opinion_ids': [1, 2, 3]}}):
        forged = await client.post('/api/briefs/quotes', json={'citation': {**citation, **change}})
        assert forged.status_code == 422 and 'changed after CourtRoom checked it' in forged.json()['detail']
