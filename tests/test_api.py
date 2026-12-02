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
    assert response.json()['milestone'] == 'G1'
    assert response.json()['courtroom_available'] is False
    schema = (await client.get('/openapi.json')).json()
    for endpoint in ('search_sources', 'fetch_source', 'credibility_signals', 'verify_quote'):
        assert '/api/' + endpoint in schema['paths']


async def test_user_input_validation(client):
    assert (await client.post('/api/search_sources', json={'query': 'x'})).status_code == 422
    assert (await client.post('/api/search_sources', json={'query': 'valid', 'limit': 100})).status_code == 422
    assert (await client.post('/api/search_sources', json={'query': 'valid', 'raw_html': True})).status_code == 422
    assert (await client.post('/api/verify_quote', json={'url_or_doi': 'https://example.edu', 'quote': 'x'})).status_code == 422


async def test_api_rejects_private_source_and_preserves_unreachable_verdict(client):
    response = await client.post('/api/verify_quote', json={
        'url_or_doi': 'http://localhost/secret', 'quote': 'This quote must never verify.'})
    assert response.status_code == 200
    assert response.json()['source']['status'] == 'BLOCKED'
    assert response.json()['quote_check']['verdict'] == 'SOURCE UNREACHABLE'
