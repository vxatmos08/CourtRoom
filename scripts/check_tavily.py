"""A focused Tavily check. Never print credentials, headers, provider bodies or raw errors."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx
from app.config import Settings
from app.credibility import WEB_DOMAINS, allowed_web_domain
from app.search import TavilyResponse


async def main():
    settings = Settings()
    if not settings.tavily_api_key.get_secret_value():
        print('Tavily: key not configured.')
        return
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        try:
            response = await client.post('https://api.tavily.com/search', headers={
                'Authorization': 'Bearer ' + settings.tavily_api_key.get_secret_value(),
            }, json={'query': 'sleep cognitive performance', 'max_results': 3,
                     'include_domains': list(WEB_DOMAINS), 'include_answer': False, 'include_raw_content': False})
            print('Tavily HTTP status:', response.status_code)
            response.raise_for_status()
            result = TavilyResponse.model_validate(response.json())
            allowed = [work for work in result.results if allowed_web_domain(work.url)]
            print('Allowlisted results:', len(allowed))
            print(json.dumps([{'title': work.title, 'url': work.url} for work in allowed], ensure_ascii=True))
        except httpx.HTTPStatusError:
            print('Tavily request rejected; response body withheld.')
        except httpx.HTTPError as exc:
            print('Tavily network error class:', type(exc).__name__)
            print('TLS certificate validation failed:', 'CERTIFICATE_VERIFY_FAILED' in str(exc))
            print('DNS resolution failed:', 'getaddrinfo' in str(exc).lower() or 'resolve' in str(exc).lower())


if __name__ == '__main__':
    asyncio.run(main())
