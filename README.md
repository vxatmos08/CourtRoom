# CourtRoom

Team: **3larpers**

Track: **02 Research**

Members: Neelava Halder, Anshu Mehta, Darshil Boliwal

RTY Buildathon #2 · roadtoycmu

Give any AI agent a research-ready web, and a courtroom that proves its citations are real.

Current milestone: **G2 — Courtroom backend implemented; mock flow checked**.
Live DeepSeek returned HTTP 402 (insufficient balance); Tavily connections timed out.
OpenAlex/Crossref and live HTML/PDF checks work. Full UI and Markdown export belong to G3.
No hosted demo has been deployed yet.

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
`deepseek-flash`, using the OpenAI Python SDK. Missing Tavily credentials explicitly disable
that provider; live search results are never replaced with mock data. `OPENALEX_API_KEY`
is optional. `RESEARCH_CONTACT_EMAIL` identifies OpenAlex/Crossref requests.

When filling keys, replace only the empty values in `.env.local`:

```dotenv
DEEPSEEK_API_KEY=your_deepseek_key
TAVILY_API_KEY=your_tavily_key
```

Save and restart the server. Never put keys in commands, screenshots or tracked files.
A key does not guarantee an account has credit. Missing DeepSeek credentials select
explicit mock mode; configured credentials that fail produce a degraded case, never
an undisclosed mock result. `force_mock: true` deliberately requests scripted behavior.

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

## G2 Courtroom

1. `GET /api/demo` returns a clearly labeled sample AI answer: one real short excerpt,
   an invented quotation, a semantic overclaim using real wording and a fabricated citation.
2. `POST /api/cases/demo` with `{}` starts the sample case. Source evidence defaults to
   a **bundled sample snapshot**, while model roles use live DeepSeek when configured.
   Use `{"force_mock":true}` for a fully scripted demonstration; use
   `{"evidence_mode":"live_fetch"}` for fresh source requests, which may be inaccessible.
3. Poll `GET /api/cases/{id}` for progress and the completed case file. Each trial includes
   source provenance, code quote result, credibility, both arguments, Judge proposal,
   constrained final ruling and an execution trace.
4. `DELETE /api/cases/{id}` stops a running case. No incomplete trial is counted as complete.

`POST /api/cases` also accepts a title, up to four validated claims (id, claim, citation,
quote), and optional `force_mock`. It fetches actual cited URLs rather than accepting
caller-supplied source text. Custom-source peer review, citation counts and retraction
status remain unknown; no unverified registry metadata is invented for them.

The Prosecutor and Defender run independently; the Judge receives both arguments.
JSON is schema-validated, with one repair attempt. Model-provided quoted passages
are checked in code and withheld if invented. Final guardrails are applied after the
Judge: NOT FOUND locks the ruling to MISCITED, inaccessible sources cannot be supported,
retracted sources cannot receive support, fuzzy overlap cannot become a verified quote,
and limited context caps confidence. Model failure cannot establish semantic support.

The harness remembers up to 20 cases in process memory, caches source reads per case,
limits active cases to two and concurrent model calls to two. Cases disappear on restart.
The model sees bounded untrusted evidence, not executable HTML, and has no posting or payment tools.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
# With the server running; uses real network requests:
.\.venv\Scripts\python.exe scripts/check_g1_live.py
# Scripted roles, no model request:
.\.venv\Scripts\python.exe scripts/check_g2.py --mock
# Live DeepSeek roles on explicitly labeled sample snapshots; needs API balance:
.\.venv\Scripts\python.exe scripts/check_g2.py
```

The live check writes `artifacts/g1-live.json` locally (ignored by Git). It checks
real scholarly search, public HTML, a public PDF parser fixture, exact/fabricated
quotes and private-address blocking. OpenAlex documentation is a fallback HTML
mechanics check, not scientific evidence. Provider/page failures stay in the report.

G2 reports: `artifacts/g2-mock.json` and `artifacts/g2-live.json`. The failed live report
is retained with sanitized errors and is never relabeled as a successful live run.
See `docs/G1-CHECKS.md` for the initial G1 evidence and `docs/G2-CHECKS.md` for the G2 checks.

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
- This is a local demo API; full UI, Markdown export and publication are pending G3.
  Public deployment hardening is pending. No database, auth, MCP, Semantic Scholar or arXiv.

Built with Python, FastAPI, Uvicorn, HTTPX, Pydantic Settings, Beautiful Soup, pypdf,
pytest, pytest-asyncio and the OpenAI Python SDK. Dependency versions used for checks are in `requirements-lock.txt`.
API references: [OpenAlex](https://help.openalex.org/api/authentication/),
[Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/),
[Tavily](https://docs.tavily.com/documentation/api-reference/endpoint/search),
[DeepSeek](https://api-docs.deepseek.com/).
