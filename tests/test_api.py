import base64

import httpx
import pytest

from app.courtlistener import CourtListener
from app.main import app


@pytest.fixture
async def client():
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
    response = await client.post('/api/briefs/argue', json={
        'proposition': 'The treaty bars local claims entirely.', 'citation': '525 U.S. 155', 'cluster_id': 1})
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
