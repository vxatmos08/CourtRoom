import asyncio
import json
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.brief import check_brief, check_quotes
from app.config import ROOT, Settings
from app.courtlistener import CourtListener, CourtListenerError
from app.debate import argue
from app.documents import DocumentError, extract
from app.llm import CourtroomAdapter
from app.models import (ArgueRequest, ArgueResult, BriefReport, BriefRequest, CitationReport, ExtractedText,
                        QuotesRequest, UploadRequest)

SAMPLE = ROOT / 'app' / 'sample_brief.json'


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.hosted_demo = os.getenv('VERCEL') == '1' or os.getenv('COURTROOM_PUBLIC_DEMO') == '1'
    # The hosted demo never spends model credits: it drops model keys. CourtListener is free, so its token stays.
    app.state.settings = (Settings(_env_file=None, openai_api_key='', deepseek_api_key='')
                          if app.state.hosted_demo else Settings())
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=8), trust_env=False,
                                 headers={'User-Agent': 'CourtRoom/0.4 (citation checker)'}) as client:
        app.state.courtlistener = CourtListener(client, app.state.settings.courtlistener_api_token.get_secret_value())
        app.state.adapter = CourtroomAdapter(app.state.settings)
        try:
            yield
        finally:
            await app.state.adapter.close()


app = FastAPI(title='CourtRoom', version='0.4.0', lifespan=lifespan,
              description='Check every case citation in a brief: the case exists, the name and year match, '
                          'and the quoted words are in the opinion. Case data from CourtListener.')
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')


@app.get('/', include_in_schema=False)
async def home():
    return FileResponse(ROOT / 'static' / 'index.html')


@app.get('/app', include_in_schema=False)
async def workspace():
    return FileResponse(ROOT / 'static' / 'app.html')


@app.get('/api/health')
async def health(request: Request):
    return {'status': 'ok',
            'courtlistener_configured': request.app.state.courtlistener.configured,
            'review_available': request.app.state.adapter.configured,
            'llm_provider': request.app.state.settings.llm_provider,
            'hosted_demo': request.app.state.hosted_demo}


def failed(exc: CourtListenerError) -> HTTPException:
    return HTTPException(exc.status, str(exc))


@app.post('/api/briefs/check', response_model=BriefReport)
async def check(body: BriefRequest, request: Request):
    try:
        return await check_brief(body.text, request.app.state.courtlistener, body.defer_quotes)
    except CourtListenerError as exc:
        raise failed(exc) from None


@app.post('/api/briefs/quotes', response_model=CitationReport)
async def quotes(body: QuotesRequest, request: Request):
    """Check one citation's pending quotations against its opinion, after a check with defer_quotes."""
    try:
        return await check_quotes(body.citation, request.app.state.courtlistener)
    except CourtListenerError as exc:
        raise failed(exc) from None


@app.post('/api/briefs/extract', response_model=ExtractedText)
async def extract_upload(body: UploadRequest):
    try:
        return await asyncio.to_thread(extract, body)
    except DocumentError as exc:
        raise HTTPException(422, str(exc)) from None


@app.get('/api/briefs/sample', response_model=BriefReport)
async def sample():
    if not SAMPLE.exists():
        raise HTTPException(404, 'The sample brief has not been recorded yet.')
    return BriefReport.model_validate(json.loads(SAMPLE.read_text(encoding='utf-8')))


@app.post('/api/briefs/argue', response_model=ArgueResult)
async def review(body: ArgueRequest, request: Request):
    if not request.app.state.adapter.configured:
        raise HTTPException(503, 'The argued review needs a model key (DEEPSEEK_API_KEY or OPENAI_API_KEY). '
                                 'It is switched off on the public demo.')
    try:
        return await argue(body, request.app.state.courtlistener, request.app.state.adapter)
    except CourtListenerError as exc:
        raise failed(exc) from None
