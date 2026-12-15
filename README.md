# CourtRoom

**Live demo:** [courtroom-eta.vercel.app](https://courtroom-eta.vercel.app/)

Team: **3larpers** · Members: Neelava Halder, Anshu Mehta, Darshil Boliwal · RTY Buildathon #2 · roadtoycmu

**Check every case in your brief.** In *Mata v. Avianca* (S.D.N.Y. 2023), lawyers were
sanctioned for a brief citing six cases that ChatGPT had invented. CourtRoom reads a brief
and checks every case citation against [CourtListener](https://www.courtlistener.com/),
Free Law Project's public case-law database:

1. **The case exists** at that volume, reporter and page.
2. **The name matches** the case actually reported there.
3. **The year matches** the decision date.
4. **Quoted words appear** in the opinion's full text.

All four run in code; none asks a model. On request, a Prosecutor, a Defender and a Judge
then argue whether the opinion supports the sentence it is cited for. Code still outranks
the Judge: a quotation that isn't in the opinion locks the ruling to *Miscited*.

**Try it:** open the live demo and choose **Open the sample brief** (or go to `/app#sample`).
The sample mixes real Supreme Court citations with citations the *Mata* court found invented.
Its results were recorded from CourtListener and are labelled as such.

## Run locally

Python 3.11+ (tested on 3.14). From this directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Or run `powershell -File .\run.ps1`. The landing page is `/`, the checker is `/app`, and the
API docs are at `/docs`.

### Configuration

`.env.local` is ignored by Git.

- `COURTLISTENER_API_TOKEN` (required for live checks). Create a free account and copy the
  token from https://www.courtlistener.com/profile/api-token/. Without it, only the recorded
  sample works. Set it in Vercel too for the live site.
- `DEEPSEEK_API_KEY` or `OPENAI_API_KEY` with `LLM_PROVIDER` (optional). Only the argued review
  uses a model. The hosted demo ignores model keys so visitors never spend credits.

## How a brief is checked

- **Input:** pasted text up to 64,000 characters (CourtListener's limit, about 50 pages), or a
  `.pdf`, `.docx` or `.txt` upload up to 3 MB. Word footnotes and endnotes are included. Scanned
  PDFs without a text layer are refused with a plain message; there is no OCR.
- **Finding citations:** CourtListener's citation lookup finds and resolves every full case
  citation. Statutes, law reviews, *id.* and *supra* are not looked up.
- **Name:** the case name written before the citation is compared, party by party, with the
  case at that citation. Generic words (Inc., Co., United States, …) are ignored.
- **Year:** the year in the parenthetical is compared with the decision date.
- **Quotes:** each quotation in the sentence before a citation is searched for in the opinion,
  after normalising whitespace, curly quotes, case and line hyphens. Bracketed alterations are
  unbracketed and ellipses split the quote into pieces that are each checked. Near matches are
  reported as *close, not exact*, never as found.
- **Parallel and string cites:** parallel citations share one name and year; every case in a
  string cite is shown against the same sentence, and a quotation is checked only against the
  case cited right after it.
- **Verdicts:** *Checks out*, *Problem* (wrong name, wrong year or a missing quotation),
  *Case not found*, or *Check by hand* (Westlaw/Lexis numbers, unknown reporters, ambiguous
  citations, near-quotes, unreadable opinions).

Nothing is stored. The brief's text is sent to CourtListener for lookup, and to the model
provider only if you ask for an argued review.

## API

| Endpoint | Body | Result |
| --- | --- | --- |
| `POST /api/briefs/check` | `{"text": "…", "defer_quotes": false}` | One entry per citation with lookup, name, year and quote checks, verdict and reasons. With `defer_quotes: true` it returns at once and leaves quotations in `pending_quotes` |
| `POST /api/briefs/quotes` | `{"citation": {…}}` | Checks one citation's `pending_quotes` against its opinion |
| `POST /api/briefs/extract` | `{"filename": "brief.pdf", "content_base64": "…"}` | Plain text from a PDF, Word or text file |
| `POST /api/briefs/argue` | `{"citation": {…}}` | Prosecutor, Defender and Judge, with a ruling constrained by code |
| `GET /api/briefs/sample` | | The recorded sample report |
| `GET /api/health` | | Which services are configured, without revealing keys |

`/quotes` and `/argue` take one citation exactly as `/check` returned it. Each citation carries a `seal`, a
signature made with a server-side key; a citation changed in any way is refused. Set `SIGNING_KEY` to choose the
key; otherwise it is derived from `COURTLISTENER_API_TOKEN`.

CourtListener allows 5 requests a minute per token, shared by every visitor; each visitor is also limited
to a few checks a minute.

Schemas are at `/openapi.json`.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
# Re-record the sample brief from scripts/sample_brief.txt (needs the token):
.\.venv\Scripts\python.exe scripts/record_sample.py
```

## Limits

- *Case not found* means not in CourtListener. It holds most published US opinions but not every
  one, so confirm in Westlaw or Lexis before treating a case as invented.
- Westlaw and Lexis numbers are proprietary and are flagged for a manual check, not called fake.
- Name matching is word-based and can miss abbreviations it has never seen; quotation matching is
  lexical, so a changed negation can still look close.
- US case law only. Not legal advice.
