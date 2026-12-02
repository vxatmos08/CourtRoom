# G1 verification

Gate status: implemented and checked locally; awaiting permission to begin G2.

## Unit/API suite

Command: `.\.venv\Scripts\python.exe -m pytest -q`

```text
...........................................................              [100%]
59 passed in 0.61s
```

Includes HTML/PDF parsing, paywalls and failures, public-IP validation, redirect
revalidation, DNS pinning with preserved Host/TLS SNI, input validation, credibility
unknowns/retractions, identity invariance, and exact/fuzzy/missing/unreachable quotes.

## Live REST checks

Command: `.\.venv\Scripts\python.exe scripts/check_g1_live.py`

Final live run started 2026-12-02T11:14:26Z (4:44:26 PM IST); exit code 0.

```text
health: ok; milestone G1
OpenAlex: ok
Crossref: ok
Tavily: not configured; skipped
search result count: 5
HTML: OK (OpenAlex authentication documentation, 13,730 characters)
real extracted passage: VERIFIED, normalized_exact, offsets [92,177)
fabricated passage: NOT FOUND
public W3C PDF parser fixture: OK, extracted "Dummy PDF file"
private URL: BLOCKED
```

Top live result: "The consequences of sleep deprivation on cognitive performance",
DOI `10.17712/nsj.2023.2.20220108`, supplied by OpenAlex, metadata heuristic score 70.

Limits actually observed: the initial NIH sleep page timed out; CDC first timed out
and returned an access-denied response in the final run. These are reported as
UNREACHABLE or PAYWALLED/access protection, with no bypass or substitute evidence.
The fallback HTML test is documentation, not scientific evidence. The W3C PDF is
a parser fixture, not a research paper. Fuzzy matching is lexical, not semantic.

Full local JSON report: `artifacts/g1-live.json` (ignored by Git).
Initial report retaining the NIH timeout: `artifacts/g1-live-initial.json`.

## Other checks

```text
python -m pip check: No broken requirements found.
python -m compileall -q app scripts tests: exit 0
git diff --check: exit 0
git check-ignore .env.local: .env.local
brief blob vs start-commit blob: identical
```

Tests required an unsandboxed run because the Windows sandbox blocked the local
socket pair Python uses to start its async event loop. No application workaround
was introduced for this environment restriction.

Both API key fields were empty during verification. `.env.local` was created with
settings and blank key fields; no secrets were printed or included in Git. Restart
the API after filling keys. DeepSeek integration is reserved for G2, and G1 has not
tested model connectivity. No Courtroom, UI, MCP server or deployment is claimed.
