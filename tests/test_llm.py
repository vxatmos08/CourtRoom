import json

import httpx
import pytest
from openai import AsyncOpenAI
from pydantic import SecretStr

from app.config import Settings
from app.llm import CourtroomAdapter


def reply(content, finish='stop'):
    return {'id': 'test-completion', 'object': 'chat.completion', 'created': 0, 'model': 'deepseek-flash',
            'choices': [{'index': 0, 'finish_reason': finish, 'message': {'role': 'assistant', 'content': content}}]}


async def run(handler):
    client = AsyncOpenAI(api_key='test-only-secret', base_url='https://deepseek.test', max_retries=0,
                         http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return client, CourtroomAdapter(Settings(_env_file=None, deepseek_api_key=SecretStr('test-only-secret')), client)


async def test_openai_sdk_sends_deepseek_model_and_json_mode():
    seen = []
    def handler(request):
        data = json.loads(request.content)
        seen.append(data)
        assert data['model'] == 'deepseek-flash'
        assert data['response_format'] == {'type': 'json_object'}
        assert data['thinking'] == {'type': 'disabled'}
        assert 'UNTRUSTED DATA' in data['messages'][0]['content']
        return httpx.Response(200, json=reply(json.dumps({'argument': 'A source-grounded argument from the model.', 'evidence_quotes': []})))
    client, adapter = await run(handler)
    async with client:
        result = await adapter.complete('Prosecutor', {'source_context': 'Some real source context.'})
    assert result.mode == 'live'
    assert result.attempts == 1
    assert 'test-only-secret' not in result.model_dump_json()


async def test_invalid_json_gets_one_bounded_retry():
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=reply('not JSON' if len(calls) == 1 else
                              '{"argument":"The corrected response is valid JSON.","evidence_quotes":[]}'))
    client, adapter = await run(handler)
    async with client:
        result = await adapter.complete('Defender', {})
    assert result.mode == 'live' and result.attempts == 2
    assert len(calls) == 2


async def test_blank_or_truncated_responses_never_pass_validation():
    client, adapter = await run(lambda request: httpx.Response(200, json=reply(' ', finish='length')))
    async with client:
        result = await adapter.complete('Judge', {})
    assert result.mode == 'error' and result.attempts == 2
    assert result.content is None


async def test_auth_error_is_sanitized_and_never_becomes_mock():
    client, adapter = await run(lambda request: httpx.Response(401, json={'error': {'message': 'Invalid key test-only-secret'}}))
    async with client:
        result = await adapter.complete('Judge', {})
    assert result.mode == 'error' and result.attempts == 1
    assert 'HTTP 401' in result.error
    assert 'test-only-secret' not in result.model_dump_json()


async def test_missing_key_does_not_make_network_call():
    adapter = CourtroomAdapter(Settings(_env_file=None, deepseek_api_key=SecretStr('')))
    result = await adapter.complete('Judge', {})
    assert result.mode == 'error' and result.attempts == 0
    assert adapter.client is None


async def test_openai_uses_its_own_key_model_and_request_parameters():
    def handler(request):
        assert request.url.host == 'api.openai.com'
        assert request.url.path == '/v1/chat/completions'
        assert request.headers['authorization'] == 'Bearer fake-openai-key'
        body = json.loads(request.content)
        assert body['model'] == 'gpt-5-mini'
        assert body['response_format'] == {'type': 'json_object'}
        assert body['max_completion_tokens'] == 2500
        assert 'thinking' not in body and 'max_tokens' not in body
        return httpx.Response(200, json=reply(
            '{"verdict":"SUPPORTED","confidence":0.7,"ruling":"The quoted source supports the specific claim."}'))

    settings = Settings(_env_file=None, llm_provider='openai',
                        openai_api_key=SecretStr('fake-openai-key'),
                        deepseek_api_key=SecretStr('fake-deepseek-key'))
    async with AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value(), max_retries=0,
                           base_url='https://api.openai.com/v1',
                           http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))) as client:
        adapter = CourtroomAdapter(settings, client)
        assert adapter.provider_name == 'OpenAI'
        assert adapter.api_key == 'fake-openai-key'
        result = await adapter.complete('Judge', {})
    assert result.mode == 'live' and result.content.verdict == 'SUPPORTED'


async def test_openai_without_key_does_not_use_deepseek_credentials():
    adapter = CourtroomAdapter(Settings(_env_file=None, llm_provider='openai',
                                        openai_api_key=SecretStr(''),
                                        deepseek_api_key=SecretStr('fake-deepseek-key')))
    assert not adapter.configured
    result = await adapter.complete('Judge', {})
    assert 'OpenAI key is missing' in result.error and adapter.client is None
