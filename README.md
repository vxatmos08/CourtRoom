# CourtRoom

Team: **3larpers**

Track: **02 Research**

Members: Neelava Halder, Anshu Mehta, Darshil Boliwal

RTY Buildathon #2 · roadtoycmu

Give any AI agent a research-ready web, and a courtroom that proves its citations are real.

Current milestone: **G1 — research harness and deterministic quote verifier**.
The Courtroom and full UI are reserved for G2/G3. No hosted demo has been deployed yet.

## Run locally

Python 3.11+ (tested on Python 3.14.7). From this directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Interactive REST documentation: http://127.0.0.1:8000/docs

`.env.local` is ignored by Git. Fill in `TAVILY_API_KEY` for curated web search and
`DEEPSEEK_API_KEY` for G2. DeepSeek is configured for `https://api.deepseek.com`, model
`deepseek-flash`; G1 does not call an LLM. Missing Tavily credentials explicitly disable
that provider; live search results are never replaced with mock data. `OPENALEX_API_KEY`
is optional. `RESEARCH_CONTACT_EMAIL` identifies OpenAlex/Crossref requests.

## G1 tools

| Endpoint | POST body | Result |
| --- | --- | --- |
| `/api/search_sources` | `{"query":"sleep cognitive performance","limit":5}` | Deduplicated, ranked OpenAlex/Crossref results; optional allowlisted Tavily results; provider status |
| `/api/fetch_source` | `{"url_or_doi":"10.2147/ndt.a930"}` | Clean text and metadata or an explicit failure status |
| `/api/credibility_signals` | A source object from search | Explainable metadata signals; unknown values remain unknown |
| `/api/verify_quote` | `{"url_or_doi":"https://example.edu/paper","quote":"Quotation to check against source text."}` | Exact/fuzzy quote result, original matched passage and offsets |

`GET /api/health` reports configuration flags without revealing keys. Request/response
schemas are published at `/openapi.json`. Inputs and upstream metadata are validated
with Pydantic; source HTML/scripts are never returned to agents.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
# With the server running; uses real network requests:
.\.venv\Scripts\python.exe scripts/check_g1_live.py
```

The live check writes `artifacts/g1-live.json` locally (ignored by Git). It checks
real scholarly search, public HTML, a public PDF parser fixture, exact/fabricated
quotes and private-address blocking. OpenAlex documentation is a fallback HTML
mechanics check, not scientific evidence. Provider/page failures stay in the report.

## Guardrails and limits

- Peer review is **unknown** unless explicitly supplied. A journal label or DOI is not proof.
- Credibility scores are explainable metadata heuristics, not factual truth or semantic support.
- Identity-invariance tests vary name, gender, religion, disability and age labels while
  holding source metadata fixed. Scores do not use those labels. This is a bounded
  regression check, not a comprehensive fairness certification.
- Exact quotes are checked in Python, with Unicode, whitespace, quote, case and line-hyphen
  normalization. Fuzzy results are labeled `PARAPHRASED` and are **lexical similarity only**;
  changed negation may retain high overlap. They never count as verified quotations.
- Inaccessible sources return `SOURCE UNREACHABLE`, distinct from `NOT FOUND`.
- No paywall bypass, OCR, browser rendering or complete retraction database. HTTP 403 can
  mean bot protection as well as a paywall. API records/search snippets are metadata, not full-text evidence.
- Fetching checks public IPs on every redirect and pins the validated IP while preserving
  TLS hostname verification. Responses are limited to 8 MiB, 40 PDF pages and 120,000 text
  characters; truncation is explicit. URL credentials and nonstandard ports are blocked.
- This is a local demo API; public deployment, abuse controls, parser isolation and the
  semantic Courtroom are outside G1. No database, auth, MCP, Semantic Scholar or arXiv.

Built with Python, FastAPI, Uvicorn, HTTPX, Pydantic Settings, Beautiful Soup, pypdf,
pytest and pytest-asyncio. Dependency versions used for checks are in `requirements-lock.txt`.
API references: [OpenAlex](https://help.openalex.org/api/authentication/),
[Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/),
[Tavily](https://docs.tavily.com/documentation/api-reference/endpoint/search),
[DeepSeek](https://api-docs.deepseek.com/).
