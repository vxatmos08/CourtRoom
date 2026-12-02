import asyncio
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request

from app.config import Settings
from app.courtroom import Courtroom
from app.credibility import credibility_signals
from app.demo import demo_definition
from app.fetcher import fetch_source
from app.llm import DeepSeekAdapter
from app.models import (CaseFile, Credibility, DemoRequest, FetchRequest, FetchResult, SearchRequest, SearchResponse,
                        Source, TrialRequest, VerifyRequest, VerifyResponse)
from app.search import search_sources
from app.verifier import verify_quote


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = Settings()
    async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=8), trust_env=False,
                                 headers={'User-Agent': 'CourtRoomResearch/0.1'}) as client:
        app.state.client = client
        app.state.courtroom = Courtroom(client, DeepSeekAdapter(app.state.settings))
        try:
            yield
        finally:
            await app.state.courtroom.close()


app = FastAPI(title='Courtroom Research', version='0.2.0', lifespan=lifespan,
              description='G2: research tools, code quote verification and a constrained Courtroom. External source text is untrusted evidence.')


@app.get('/api/health')
async def health(request: Request):
    settings = request.app.state.settings
    return {'status': 'ok', 'milestone': 'G2',
            'tavily_configured': bool(settings.tavily_api_key.get_secret_value()),
            'deepseek_configured': bool(settings.deepseek_api_key.get_secret_value()),
            'courtroom_available': True,
            'courtroom_mode': 'live' if request.app.state.courtroom.adapter.configured else 'mock'}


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


@app.get('/api/demo')
async def demo():
    return demo_definition()


@app.post('/api/cases/demo', response_model=CaseFile, status_code=202)
async def run_demo(body: DemoRequest, request: Request):
    try:
        return request.app.state.courtroom.submit_demo(body.force_mock, body.evidence_mode == 'sample_snapshot')
    except RuntimeError as exc:
        raise HTTPException(429, str(exc)) from None


@app.post('/api/cases', response_model=CaseFile, status_code=202)
async def run_case(body: TrialRequest, request: Request):
    try:
        return request.app.state.courtroom.submit(body.title, body.claims, False, False, body.force_mock)
    except RuntimeError as exc:
        raise HTTPException(429, str(exc)) from None


@app.get('/api/cases/{case_id}', response_model=CaseFile)
async def get_case(case_id: str, request: Request):
    case = request.app.state.courtroom.cases.get(case_id)
    if case is None:
        raise HTTPException(404, 'Case not found or expired from local memory.')
    return case


@app.delete('/api/cases/{case_id}', response_model=CaseFile)
async def stop_case(case_id: str, request: Request):
    case = await request.app.state.courtroom.cancel(case_id)
    if case is None:
        raise HTTPException(404, 'Case not found or expired from local memory.')
    return case
