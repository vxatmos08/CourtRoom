import asyncio
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request

from app.config import Settings
from app.credibility import credibility_signals
from app.fetcher import fetch_source
from app.models import (Credibility, FetchRequest, FetchResult, SearchRequest, SearchResponse,
                        Source, VerifyRequest, VerifyResponse)
from app.search import search_sources
from app.verifier import verify_quote


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = Settings()
    async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=8), trust_env=False,
                                 headers={'User-Agent': 'CourtRoomResearch/0.1'}) as client:
        app.state.client = client
        yield


app = FastAPI(title='Courtroom Research', version='0.1.0', lifespan=lifespan,
              description='G1: typed research tools and deterministic quote verification. External source text is untrusted evidence.')


@app.get('/api/health')
async def health(request: Request):
    settings = request.app.state.settings
    return {'status': 'ok', 'milestone': 'G1',
            'tavily_configured': bool(settings.tavily_api_key.get_secret_value()),
            'deepseek_configured': bool(settings.deepseek_api_key.get_secret_value()),
            'courtroom_available': False}


@app.post('/api/search_sources', response_model=SearchResponse)
async def search(body: SearchRequest, request: Request):
    return await search_sources(body, request.app.state.client, request.app.state.settings)


@app.post('/api/fetch_source', response_model=FetchResult)
async def fetch(body: FetchRequest, request: Request):
    return await fetch_source(body.url_or_doi, request.app.state.client)


@app.post('/api/credibility_signals', response_model=Credibility)
async def credibility(body: Source):
    return credibility_signals(body)


@app.post('/api/verify_quote', response_model=VerifyResponse)
async def verify(body: VerifyRequest, request: Request):
    result = await fetch_source(body.url_or_doi, request.app.state.client)
    verdict = await asyncio.to_thread(verify_quote, body.quote, result)
    return VerifyResponse(source=result, quote_check=verdict)
