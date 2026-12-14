import asyncio
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import ROOT, Settings
from app.courtroom import Courtroom
from app.credibility import credibility_signals
from app.demo import demo_claims, demo_definition
from app.fetcher import fetch_source
from app.export import case_markdown
from app.llm import CourtroomAdapter
from app.models import (CaseFile, Credibility, DemoRequest, FetchRequest, FetchResult, SearchRequest, SearchResponse,
                        Source, TrialRequest, VerifyRequest, VerifyResponse)
from app.search import search_sources
from app.verifier import verify_quote


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.hosted_demo = os.getenv('VERCEL') == '1' or os.getenv('COURTROOM_PUBLIC_DEMO') == '1'
    # The hosted demo drops model and paid-search keys, except Exa: set EXA_API_KEY on Vercel to opt in.
    app.state.settings = (
        Settings(_env_file=None, openai_api_key='', deepseek_api_key='',
                 tavily_api_key='', openalex_api_key='')
        if app.state.hosted_demo else Settings()
    )
    async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=8), trust_env=False,
                                 headers={'User-Agent': 'CourtRoomResearch/0.1'}) as client:
        app.state.client = client
        app.state.courtroom = Courtroom(client, CourtroomAdapter(app.state.settings))
        try:
            yield
        finally:
            await app.state.courtroom.close()


app = FastAPI(title='Courtroom Research', version='0.3.0', lifespan=lifespan,
              description='Research tools, code quote verification and a constrained Courtroom.')
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')


@app.get('/', include_in_schema=False)
async def home():
    return FileResponse(ROOT / 'static' / 'index.html')


@app.get('/app', include_in_schema=False)
async def workspace():
    return FileResponse(ROOT / 'static' / 'app.html')


@app.get('/api/health')
async def health(request: Request):
    settings = request.app.state.settings
    return {'status': 'ok', 'milestone': 'G3',
            'tavily_configured': bool(settings.tavily_api_key.get_secret_value()),
            'exa_configured': bool(settings.exa_api_key.get_secret_value()),
            'deepseek_configured': bool(settings.deepseek_api_key.get_secret_value()),
            'openai_configured': bool(settings.openai_api_key.get_secret_value().strip()),
            'llm_provider': settings.llm_provider,
            'hosted_demo': request.app.state.hosted_demo,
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
    courtroom = request.app.state.courtroom
    snapshot = body.evidence_mode == 'sample_snapshot'
    if request.app.state.hosted_demo:
        return await finish_hosted_case(courtroom, 'Can we trust a published claim? (sample)', demo_claims(), True, snapshot)
    try:
        return courtroom.submit_demo(body.force_mock, snapshot)
    except RuntimeError as exc:
        raise HTTPException(429, str(exc)) from None


@app.post('/api/cases', response_model=CaseFile, status_code=202)
async def run_case(body: TrialRequest, request: Request):
    courtroom = request.app.state.courtroom
    if request.app.state.hosted_demo:
        return await finish_hosted_case(courtroom, body.title, body.claims, False, False)
    try:
        return courtroom.submit(body.title, body.claims, False, False, body.force_mock)
    except RuntimeError as exc:
        raise HTTPException(429, str(exc)) from None


async def finish_hosted_case(courtroom, title, claims, sample, snapshot):
    case = await courtroom.run_hosted(title, claims, sample, snapshot)
    case.markdown = case_markdown(case)
    return case


@app.get('/api/cases/{case_id}', response_model=CaseFile)
async def get_case(case_id: str, request: Request):
    case = request.app.state.courtroom.cases.get(case_id)
    if case is None:
        raise HTTPException(404, 'Case not found or expired from local memory.')
    return case


@app.get('/api/cases/{case_id}/export', response_class=Response)
async def export_case(case_id: str, request: Request):
    case = await get_case(case_id, request)
    if case.status == 'running':
        raise HTTPException(409, 'Wait for the case to finish or stop it before exporting.')
    return Response(case_markdown(case), media_type='text/markdown',
                    headers={'Content-Disposition': f'attachment; filename="courtroom-{case.id}.md"',
                             'Cache-Control': 'no-store'})


@app.delete('/api/cases/{case_id}', response_model=CaseFile)
async def stop_case(case_id: str, request: Request):
    case = await request.app.state.courtroom.cancel(case_id)
    if case is None:
        raise HTTPException(404, 'Case not found or expired from local memory.')
    return case
