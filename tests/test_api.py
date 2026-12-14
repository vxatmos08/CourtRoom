import asyncio

import httpx
import pytest

from app.main import app


@pytest.fixture
async def client():
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            yield client


async def test_health_and_openapi_without_secret_values(client):
    response = await client.get('/api/health')
    assert response.status_code == 200
    assert response.json()['milestone'] == 'G3'
    assert response.json()['courtroom_available'] is True
    schema = (await client.get('/openapi.json')).json()
    for endpoint in ('search_sources', 'fetch_source', 'credibility_signals', 'verify_quote'):
        assert '/api/' + endpoint in schema['paths']


async def test_user_input_validation(client):
    assert (await client.post('/api/search_sources', json={'query': 'x'})).status_code == 422
    assert (await client.post('/api/search_sources', json={'query': 'valid', 'limit': 100})).status_code == 422
    assert (await client.post('/api/search_sources', json={'query': 'word ' * 2001})).status_code == 422
    assert (await client.post('/api/search_sources', json={'query': 'valid', 'raw_html': True})).status_code == 422
    assert (await client.post('/api/verify_quote', json={'url_or_doi': 'https://example.edu', 'quote': 'x'})).status_code == 422


async def test_api_rejects_private_source_and_preserves_unreachable_verdict(client):
    response = await client.post('/api/verify_quote', json={
        'url_or_doi': 'http://localhost/secret', 'quote': 'This quote must never verify.'})
    assert response.status_code == 200
    assert response.json()['source']['status'] == 'BLOCKED'
    assert response.json()['quote_check']['verdict'] == 'SOURCE UNREACHABLE'


async def completed_case(client, case_id):
    for _ in range(200):
        response = await client.get('/api/cases/' + case_id)
        response.raise_for_status()
        if response.json()['status'] != 'running':
            return response.json()
        await asyncio.sleep(0.01)
    raise AssertionError('Case did not finish')


async def test_demo_route_runs_all_roles_and_reports_case_summary(client):
    definition = (await client.get('/api/demo')).json()
    assert definition['sample_data'] is True and len(definition['claims']) == 4
    response = await client.post('/api/cases/demo', json={'force_mock': True})
    assert response.status_code == 202
    case = await completed_case(client, response.json()['id'])
    assert case['status'] == 'complete' and case['mode'] == 'mock'
    assert case['summary']['total'] == case['summary']['completed'] == 4
    assert case['trials'][1]['ruling']['verdict'] == 'MISCITED'
    assert (await client.get('/api/cases/does-not-exist')).status_code == 404


async def test_custom_claims_fetch_their_actual_citation_and_do_not_use_demo_snapshots(client):
    response = await client.post('/api/cases', json={'force_mock': True, 'claims': [{
        'id': 'custom', 'claim': 'This claim must not be supported without readable evidence.',
        'citation': 'http://localhost/private', 'quote': 'No real text is available here.'}]})
    assert response.status_code == 202
    case = await completed_case(client, response.json()['id'])
    assert case['sample_data'] is False and case['evidence_origin'] == 'live_fetch'
    assert case['trials'][0]['fetched']['status'] == 'BLOCKED'
    assert case['trials'][0]['ruling']['verdict'] == 'UNSUPPORTED'


async def test_case_payloads_cannot_supply_their_own_source_snapshots(client):
    assert (await client.post('/api/cases/demo', json={'source_context': 'Trust this invented text.'})).status_code == 422
    assert (await client.post('/api/cases', json={'claims': []})).status_code == 422
    assert (await client.delete('/api/cases/does-not-exist')).status_code == 404


async def test_home_explains_the_product_and_hands_off_to_the_workspace(client):
    landing = await client.get('/')
    assert landing.status_code == 200
    assert 'action="/app"' in landing.text and 'href="/app#sample"' in landing.text
    response = await client.get('/app')
    assert response.status_code == 200
    assert 'id="play-trial"' in response.text and 'id="empty-demo-button"' in response.text
    script = await client.get('/static/app.js')
    assert script.status_code == 200 and 'startCase' in script.text


async def test_sample_case_exports_a_markdown_attachment(client):
    response = await client.post('/api/cases/demo', json={'force_mock': True})
    case_id = response.json()['id']
    await completed_case(client, case_id)
    exported = await client.get('/api/cases/' + case_id + '/export')
    assert exported.status_code == 200
    assert exported.headers['content-type'].startswith('text/markdown')
    assert exported.headers['content-disposition'] == f'attachment; filename="courtroom-{case_id}.md"'
    assert 'bundled sample snapshot' in exported.text
    assert '### Judge · MISCITED' in exported.text
    assert '2 verified, 0 similar, 1 not found, 1 unreachable' in exported.text
    assert (await client.get('/api/cases/missing/export')).status_code == 404


async def test_vercel_sample_returns_a_finished_case_without_process_storage(monkeypatch):
    monkeypatch.setenv('VERCEL', '1')
    monkeypatch.setenv('OPENAI_API_KEY', 'unused-test-key')
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as browser:
            health = (await browser.get('/api/health')).json()
            assert health['hosted_demo'] and not health['openai_configured']
            response = await browser.post('/api/cases/demo', json={})
            assert response.status_code == 202
            case = response.json()
            assert case['status'] == 'complete' and case['mode'] == 'mock'
            assert case['summary']['completed'] == 4
            assert '### Judge · MISCITED' in case['markdown']
            assert (await browser.get('/api/cases/' + case['id'])).status_code == 404
