# G2: Courtroom checkpoint

Implemented locally. Scripted mock verification passes. Live model verification is
blocked by DeepSeek HTTP 402, documented by DeepSeek as insufficient API balance.
G3 has not started.

## G1 follow-up

The supplied keys were saved only in ignored `.env.local`. No key values are printed
in diagnostics, HTTP failures, case files or this report.

Live follow-up started 2026-12-02T11:32:58Z (5:02:58 PM IST):

```text
OpenAlex: ok
Crossref: ok
ranked sources: 5
HTML extraction: OK (OpenAlex documentation fallback)
PDF parser smoke test: OK (public W3C fixture)
real passage: VERIFIED
fabricated passage: NOT FOUND
private URL: BLOCKED
Tavily: network error or timeout; no results substituted
```

A focused Tavily retry returned ConnectTimeout, without a TLS validation or DNS
resolution error. A separate `curl -4 -I` request to the API host also timed out.
This does not establish whether the Tavily key is valid. No TLS or network protections
were disabled. The G1 live script now fails its exit status if a configured provider
fails, even when the remaining providers return usable results.

## Unit and API tests

Command: `.\.venv\Scripts\python.exe -m pytest -q`

```text
........................................................................ [ 85%]
............                                                             [100%]
84 passed in 2.05s
```

New checks cover the three-role sequence and Judge input, immutable NOT FOUND guard,
unreachable/retracted evidence, fuzzy-match limits, partial-context confidence,
invented model passages including quotes embedded in prose, invalid JSON repair,
sanitized provider errors, cancellation, bounded case memory and REST sample/custom flows.
Mock-transport tests exercise the actual OpenAI SDK request and response adapter;
they do not claim successful live DeepSeek inference.

## Scripted sample through the running REST API

Command: `.\.venv\Scripts\python.exe scripts/check_g2.py --mock`

```text
Case status: complete; mode: mock
4 trials completed
quote checks: 2 VERIFIED, 1 NOT FOUND, 1 SOURCE UNREACHABLE
final rulings: 1 SUPPORTED, 1 MISCITED, 2 UNSUPPORTED
G2 checks passed (scripted mock).
```

The two exact quote checks reuse the same real excerpt to demonstrate that accurate
wording does not guarantee a valid interpretation. The snapshot contains only a short
attributed excerpt from Ioannidis (2005), not the full paper. NOT FOUND is explicitly
scoped to the checked excerpt. The fake citation is a labeled fixture, not a claimed
successful live registry lookup. `sample_data` and `evidence_origin` are explicit.

## Live DeepSeek attempt

Command: `.\.venv\Scripts\python.exe scripts/check_g2.py`

```text
Case status: complete; mode: degraded
DeepSeek returned HTTP 402; no mock result substituted.
live smoke assertion: failed (correctly; no live model output was available)
```

Prosecutor, Defender and Judge calls were rejected with HTTP 402. Code quote results
and code guardrails still ran. The narrow supported sample claim remained semantically
unassessed, with an UNSUPPORTED ruling and zero confidence. No rejected model request
was replaced by a mock argument. User action: add API credit, then retry live checks.

Raw local reports (ignored): `artifacts/g2-live.json`, `artifacts/g2-mock.json`,
`artifacts/g1-live.json`. They contain evidence/results and sanitized errors, not keys.

## Runtime and limitations

- OpenAI Python SDK, DeepSeek base URL `https://api.deepseek.com`, model `deepseek-flash`.
- JSON mode; thinking explicitly disabled for bounded latency. One schema repair attempt.
- Source reads cached per case; up to 20 process-local cases and two active cases.
- `DELETE /api/cases/{id}` stops work; restarting the server clears all case memory.
- Custom cases fetch live cited sources; unsourced metadata stays unknown. No arbitrary
  user-provided source snapshot can bypass the fetcher.
- G3 still needs the static UI, research/pasted-answer journey, Markdown export and demo script.
- Live model quality and fairness are not validated while account balance blocks inference.
- No public deployment or GitHub push is claimed for this local checkpoint.

Official references:
[DeepSeek error codes](https://api-docs.deepseek.com/quick_start/error_codes/),
[JSON output](https://api-docs.deepseek.com/guides/json_mode/),
[thinking-mode configuration](https://api-docs.deepseek.com/guides/thinking_mode/),
[OpenAI Python SDK](https://github.com/openai/openai-python).
