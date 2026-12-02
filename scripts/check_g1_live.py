"""Run explicitly against a booted local API. No fixture data and no key logging."""
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx


def main():
    report = {'checked_at': datetime.now(timezone.utc).isoformat()}
    with httpx.Client(base_url='http://127.0.0.1:8000', timeout=90, trust_env=False) as client:
        response = client.get('/api/health')
        response.raise_for_status()
        report['health'] = response.json()
        response = client.post('/api/search_sources', json={'query': 'sleep cognitive performance', 'limit': 5})
        response.raise_for_status()
        result = response.json()
        report['search'] = {'mode': result['mode'], 'providers': result['provider_status'],
                            'count': len(result['sources']), 'sources': [
                                {'title': item['source']['title'], 'url': item['source']['url'],
                                 'provider': item['source']['provider'], 'score': item['credibility']['score']}
                                for item in result['sources']]}
        report['html_attempts'] = []
        for url in ('https://www.cdc.gov/sleep/about/index.html',
                    'https://help.openalex.org/api/authentication/'):
            response = client.post('/api/fetch_source', json={'url_or_doi': url})
            response.raise_for_status()
            fetched = response.json()
            report['html_attempts'].append({key: fetched[key] for key in ('url', 'status', 'detail')})
            if fetched['status'] == 'OK':
                break
        report['html'] = {key: fetched[key] for key in ('url', 'status', 'title', 'detail')}
        report['html']['characters'] = len(fetched['text'])
        if fetched['status'] == 'OK':
            # A mechanics check using text actually fetched, not a claim of semantic support.
            quote = ' '.join(fetched['text'].split()[20:40])
            checks = {}
            for label, quote_text in [('real_passage', quote), ('fabricated_passage',
                    'Purple unicorns eliminate all human sleep requirements within forty seconds.')]:
                verified = client.post('/api/verify_quote', json={'url_or_doi': fetched['url'], 'quote': quote_text})
                verified.raise_for_status()
                checks[label] = verified.json()['quote_check']
            report['quote_checks'] = checks
        response = client.post('/api/fetch_source', json={
            'url_or_doi': 'https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf'})
        response.raise_for_status()
        pdf = response.json()
        report['pdf_parser_smoke_test'] = {'url': pdf['url'], 'status': pdf['status'],
                                           'text': pdf['text'], 'detail': pdf['detail']}
        response = client.post('/api/fetch_source', json={'url_or_doi': 'http://127.0.0.1/secret'})
        response.raise_for_status()
        report['private_url'] = response.json()['status']
    output = Path(__file__).resolve().parent.parent / 'artifacts' / 'g1-live.json'
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report, indent=2, ensure_ascii=True))
    assert report['search']['count'] > 0, 'No real search results returned; inspect provider status.'
    assert report['html']['status'] == 'OK', 'Live HTML could not be fetched.'
    assert report['quote_checks']['real_passage']['verdict'] == 'VERIFIED'
    assert report['quote_checks']['fabricated_passage']['verdict'] == 'NOT FOUND'
    assert report['pdf_parser_smoke_test']['status'] == 'OK'
    assert report['private_url'] == 'BLOCKED'
    failed = {name: state for name, state in report['search']['providers'].items()
              if state != 'ok' and not state.startswith('not configured')}
    assert not failed, 'Configured search provider failed; inspect provider status in the saved report.'


if __name__ == '__main__':
    main()
