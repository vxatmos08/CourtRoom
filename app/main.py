import asyncio
import json
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.brief import check_brief, check_quotes
from app.config import ROOT, Settings
from app.courtlistener import REQUEST_SECONDS, CourtListener, CourtListenerError
from app.debate import argue
from app.documents import DocumentError, extract
from app.llm import CourtroomAdapter
from app.models import (ArgueInput, ArgueRequest, ArgueResult, BriefReport, BriefRequest, CitationReport,
                        ExtractedText, QuotesRequest, UploadRequest)
from app.seal import key_from, seal, sealed

SAMPLE = ROOT / 'app' / 'sample_brief.json'


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.hosted_demo = os.getenv('VERCEL') == '1' or os.getenv('COURTROOM_PUBLIC_DEMO') == '1'
    # The hosted demo never spends model credits: it drops model keys. CourtListener is free, so its token stays.
    app.state.settings = (Settings(_env_file=None, openai_api_key='', deepseek_api_key='')
                          if app.state.hosted_demo else Settings())
    async with httpx.AsyncClient(timeout=httpx.Timeout(REQUEST_SECONDS, connect=8), trust_env=False,
                                 headers={'User-Agent': 'CourtRoom/0.4 (citation checker)'}) as client:
        app.state.courtlistener = CourtListener(client, app.state.settings.courtlistener_api_token.get_secret_value())
        app.state.seal_key = key_from(app.state.settings.signing_key.get_secret_value(),
                                      app.state.settings.courtlistener_api_token.get_secret_value())
        app.state.adapter = CourtroomAdapter(app.state.settings)
        try:
            yield
        finally:
            await app.state.adapter.close()


app = FastAPI(title='CourtRoom', version='0.4.0', lifespan=lifespan,
              description='Check every case citation in a brief: the case exists, the name and year match, '
                          'and the quoted words are in the opinion. Case data from CourtListener.')
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')

# Requests a minute from one address. CourtListener allows the whole site 5 a minute, so one visitor must not
# be able to spend it all. This counts per server instance; it is a brake, not a guarantee.
LIMITS = {'/api/briefs/check': 4, '/api/briefs/quotes': 30, '/api/briefs/extract': 10, '/api/briefs/argue': 6}
recent: dict[tuple[str, str], deque] = defaultdict(deque)
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


def visitor(request: Request) -> str:
    forwarded = request.headers.get('x-forwarded-for', '')
    return forwarded.split(',')[0].strip() or (request.client.host if request.client else 'unknown')


@app.middleware('http')
async def guard(request: Request, call_next):
    limit = LIMITS.get(request.url.path) if request.method == 'POST' else None
    if limit:
        key, now = (visitor(request), request.url.path), time.monotonic()
        stamps = recent[key]
        while stamps and now - stamps[0] > 60:
            stamps.popleft()
        if len(stamps) >= limit:
            wait = int(61 - (now - stamps[0]))
            return JSONResponse({'detail': f'Too many requests from your connection. Try again in {wait} seconds.'},
                                status_code=429, headers={'Retry-After': str(wait)})
        stamps.append(now)
        if len(recent) > 5000:  # forget idle visitors
            for stale in [item for item, times in recent.items() if not times or now - times[-1] > 60]:
                del recent[stale]
    response = await call_next(request)
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    response.headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=(), usb=()')
    response.headers.setdefault('Cross-Origin-Opener-Policy', 'same-origin')
    response.headers.setdefault('Strict-Transport-Security', 'max-age=63072000; includeSubDomains')
    if not request.url.path.startswith(('/docs', '/redoc')):  # the API docs page loads its scripts from a CDN
        response.headers.setdefault('Content-Security-Policy', CSP)
        response.headers.setdefault('X-Frame-Options', 'DENY')
    if request.url.path in ('/', '/app', '/api/briefs/sample'):
        response.headers.setdefault('Cache-Control', 'public, max-age=0, s-maxage=300, stale-while-revalidate=86400')
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    # Say what is wrong without echoing the input back: a rejected upload can be megabytes.
    errors = exc.errors()
    if any(list(error.get('loc', ()))[-1:] == ['content_base64'] and error.get('type') == 'string_too_long' for error in errors):
        return JSONResponse({'detail': 'Files can be up to 3 MB.'}, status_code=422)
    if any(list(error.get('loc', ()))[-1:] == ['text'] and error.get('type') == 'string_too_long' for error in errors):
        return JSONResponse({'detail': 'A brief can be up to 64,000 characters (about 50 pages).'}, status_code=422)
    return JSONResponse({'detail': [{key: error[key] for key in ('loc', 'msg', 'type') if key in error}
                                    for error in errors]}, status_code=422)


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


def sealed_report(request: Request, report: BriefReport) -> BriefReport:
    for citation in report.citations:
        seal(request.app.state.seal_key, citation)
    return report


def trusted(request: Request, citation: CitationReport):
    if not sealed(request.app.state.seal_key, citation):
        raise HTTPException(422, 'This citation was changed after CourtRoom checked it, or came from another server. '
                                 'Run the check again.')


@app.post('/api/briefs/check', response_model=BriefReport)
async def check(body: BriefRequest, request: Request):
    try:
        return sealed_report(request, await check_brief(body.text, request.app.state.courtlistener, body.defer_quotes))
    except CourtListenerError as exc:
        raise failed(exc) from None


@app.post('/api/briefs/quotes', response_model=CitationReport)
async def quotes(body: QuotesRequest, request: Request):
    """Check one citation's pending quotations against its opinion, after a check with defer_quotes."""
    trusted(request, body.citation)
    if not body.citation.pending_quotes or not body.citation.case:
        raise HTTPException(422, 'This citation has no quotations waiting to be checked.')
    body.citation.quotes = []
    try:
        return seal(request.app.state.seal_key, await check_quotes(body.citation, request.app.state.courtlistener))
    except CourtListenerError as exc:
        raise failed(exc) from None


@app.post('/api/briefs/extract', response_model=ExtractedText)
async def extract_upload(body: UploadRequest):
    try:
        return await asyncio.to_thread(extract, body)
    except DocumentError as exc:
        raise HTTPException(422, str(exc)) from None


@app.get('/api/briefs/sample', response_model=BriefReport)
async def sample(request: Request):
    if not SAMPLE.exists():
        raise HTTPException(404, 'The sample brief has not been recorded yet.')
    return sealed_report(request, BriefReport.model_validate(json.loads(SAMPLE.read_text(encoding='utf-8'))))


@app.post('/api/briefs/argue', response_model=ArgueResult)
async def review(body: ArgueInput, request: Request):
    """Argue whether one checked citation supports its sentence. The quote results come from the sealed citation,
    so a caller cannot hide a failed quotation from the Judge."""
    if not request.app.state.adapter.configured:
        raise HTTPException(503, 'The argued review needs a model key (DEEPSEEK_API_KEY or OPENAI_API_KEY). '
                                 'It is switched off on the public demo.')
    citation = body.citation
    trusted(request, citation)
    if not citation.case or len(citation.proposition) < 12:
        raise HTTPException(422, 'Only a found case with a sentence before it can be argued.')
    review_request = ArgueRequest(proposition=citation.proposition[-4000:], citation=citation.citation[:300],
                                  cluster_id=citation.case.cluster_id,
                                  quote_verdicts=[check.result.verdict for check in citation.quotes][:12])
    try:
        return await argue(review_request, request.app.state.courtlistener, request.app.state.adapter)
    except CourtListenerError as exc:
        raise failed(exc) from None
