# CourtRoom

**Live demo:** [courtroom-eta.vercel.app](https://courtroom-eta.vercel.app/)

Team: **3larpers**

Track: **02 Research**

Members: Neelava Halder, Anshu Mehta, Darshil Boliwal

RTY Buildathon #2 · roadtoycmu

Give any AI agent a research-ready web, and a courtroom that proves its citations are real.

**Run the demo locally** with `powershell -File .\run.ps1` from this checkout on
Windows. Requires Python 3.11+ and Internet access to install dependencies.
Open [CourtRoom on localhost](http://127.0.0.1:8000).

CourtRoom checks quoted citations in code and puts each claim through a
Prosecutor, Defender, and Judge review. The G3 interface supports source search,
pasted-answer review, a four-claim sample, and Markdown export.

## Run locally

Python 3.11+ (tested on Python 3.14.7). From this directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Interactive REST documentation: http://127.0.0.1:8000/docs

The scripted sample runs without an API key. If a live provider is configured,
select **Use scripted model responses** to run the sample without making model calls.
Pass `-Port 8002` to the launcher if another server is listening on port 8000.

### Use the workspace

- **Research a question.** Enter up to 2,000 words in the Trial workspace. The
  search service keeps your full brief and shows the shorter excerpt used for
  scholarly search. Open a result and select a
  passage from the fetched text. Add the selection to a claim, then write the
  assertion you want the Courtroom to evaluate.
- **Audit an answer.** Paste prose with inline URLs, DOIs, or Markdown links.
  Extraction pairs links with nearby double-quoted text. Review the pairings and
  fill in missing quotes before submitting. Up to four claims fit in one case.
- **Run sample case.** Open the bundled evidence and watch each verdict arrive.
  Open any claim to see its quote check, credibility signals, arguments, and ruling.
  Stop an active case or download Markdown when the case finishes.
- **Eval and rules.** Compare delivery before and after exact-quote filtering
  on the bundled case. This comparison does not measure model improvement on unseen claims.
- **Numbers mode.** Recompute a growth claim from the bundled synthetic CSV in the browser.

### 60-second demo script

| Time | Show and say |
| --- | --- |
| 0–10s | Open CourtRoom. “A citation can point to a real paper and still contain an invented quote.” |
| 10–20s | Select **Use scripted model responses**, then **Run sample case**. “This sample uses bundled evidence and scripted debate. Python still checks the quotes.” |
| 20–35s | Expand Claims 1 and 2. Point to the highlighted passage in Claim 1 and the `NOT FOUND` result in Claim 2. “The Judge cannot override a missing quotation.” |
| 35–50s | Expand Claim 3. “Here the quotation is exact, but the conclusion goes beyond the evidence.” |
| 50–60s | Download the Markdown case file. Show the research and audit tabs so viewers know where to start their own case. |

For a live model recording, leave the scripted checkbox clear and use a configured
provider with available credits. Record the completed case separately if model
latency would exceed the 60-second script.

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

To use OpenAI for the three Courtroom roles, set these fields in `.env.local`:

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=your_openai_project_key
OPENAI_MODEL=gpt-5-mini
```

The OpenAI API project needs available credit and access to the model. Set
`LLM_PROVIDER=deepseek` to select DeepSeek. Save and restart the server.
Keep keys out of commands, screenshots and tracked files. If the selected provider's
key is blank, the sample runs in labeled mock mode. Failed live requests produce
a degraded case. Set `force_mock: true` to request the scripted sample explicitly.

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
   a **bundled sample snapshot**, while model roles use the selected provider when configured.
   Use `{"force_mock":true}` for a fully scripted demonstration; use
   `{"evidence_mode":"live_fetch"}` for fresh source requests, which may be inaccessible.
3. Poll `GET /api/cases/{id}` for progress and the completed case file. Each trial includes
   source provenance, code quote result, credibility, both arguments, Judge proposal,
   constrained final ruling and an execution trace.
4. `DELETE /api/cases/{id}` stops a running case. No incomplete trial is counted as complete.
5. `GET /api/cases/{id}/export` downloads Markdown for a finished or stopped case.
   The regular case endpoint returns the structured JSON case file.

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
# Live model roles on labeled sample snapshots. Requires API credit:
.\.venv\Scripts\python.exe scripts/check_g2.py
```

The live check writes `artifacts/g1-live.json` locally (ignored by Git). It checks
real scholarly search, public HTML, a public PDF parser fixture, exact/fabricated
quotes and private-address blocking. OpenAlex documentation is a fallback HTML
mechanics check, not scientific evidence. Provider/page failures stay in the report.

The G2 smoke check writes local reports to `artifacts/g2-mock.json` and
`artifacts/g2-live.json`. The live report reflects the latest provider run.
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
- The Vercel demo runs cases within the request and returns Markdown with the
  result. It uses scripted arguments, live public-source tools and Python quote
  checks. The local version supports live model calls and polling with cancellation.
- No database, MCP, Semantic Scholar or arXiv.

Built with Python, FastAPI, Uvicorn, HTTPX, Pydantic Settings, Beautiful Soup, pypdf,
pytest, pytest-asyncio and the OpenAI Python SDK. Dependency versions used for checks are in `requirements-lock.txt`.
API references: [OpenAlex](https://help.openalex.org/api/authentication/),
[Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/),
[Tavily](https://docs.tavily.com/documentation/api-reference/endpoint/search),
[DeepSeek](https://api-docs.deepseek.com/).
