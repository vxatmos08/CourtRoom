# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Two primary audiences, served equally:

- **People reviewing AI-written reports.** Students, researchers, analysts and editors who have a claim, a link or DOI, and a quotation, and need to know before they publish or submit whether the source says those words and whether those words support the claim.
- **AI agents and the developers building their harnesses.** The FastAPI tool endpoints (`/api/search_sources`, `/api/fetch_source`, `/api/credibility_signals`, `/api/verify_quote`, `/api/cases`) give an agent a research-ready web and a citation check it can call. The web UI is also a visible demonstration of that harness.

A third audience is secondary: people evaluating CourtRoom as a portfolio piece (recruiters, interviewers, buildathon judges), who usually arrive through the live demo and spend about a minute on it.

## Product Purpose

CourtRoom checks whether a source supports a claim. It keeps two questions apart that are easy to confuse:

1. **Did the source say those words?** Python fetches the source and checks the quotation in code.
2. **Do those words support the claim?** A Prosecutor, a Defender and a Judge argue the claim against the evidence. The Judge cannot override a failed quote check.

Success means a reviewer catches an invented quote, a dead or inaccessible source, or an overclaim (a real quote stretched past what it supports), and narrows the claim or finds better evidence before it is published.

## Positioning

The quote check is deterministic code, not model judgment, and code guardrails constrain the model's ruling: NOT FOUND locks the verdict to MISCITED, an inaccessible source cannot be supported, a retracted source cannot be supported, a fuzzy match never becomes a verified quote, and limited context caps confidence. "Real link, real quote, misleading claim" is a failure the product catches by design.

## Operating Context

- Built at RTY Buildathon #2 (2 Dec 2026, Track 02 Research, team 3larpers). After the buildathon it continues as a **portfolio showcase**: first impressions and the 60-second demo path (README) matter most, while the tool stays honest and usable for real checks.
- Live demo on Vercel (https://courtroom-eta.vercel.app/) runs scripted arguments with live source retrieval and Python quote checks. The local build (`run.ps1`, FastAPI + Uvicorn) supports live model calls (DeepSeek or OpenAI), polling and cancellation.
- Workspaces: **Trial** (research a question, audit a pasted answer, run the sample case, build up to four claims, read the case file), **Eval and rules** (bare vs harnessed delivery on the bundled case), **Numbers mode** (recompute a growth claim from a bundled synthetic CSV).
- Output: a structured case file and a Markdown export.

## Capabilities and Constraints

- Sources: OpenAlex and Crossref, plus Tavily web search when configured. Live results are never replaced with mock data.
- Quote results: **Verified**, **Paraphrased** (lexical similarity only, never counted as verified), **Not found**, **Source unreachable** (kept separate from Not found).
- Claim verdicts: **supported**, **partially supported**, **unsupported**, **miscited**.
- Credibility signals are explainable metadata heuristics. Unknowns (peer review, citation counts and retraction status for custom sources) stay "unknown" and are never invented.
- Limits: no paywall bypass, no OCR, no browser rendering, no full retraction database. 8 MiB / 40 PDF pages / 120,000 characters per source, with explicit truncation. Cases live in process memory (up to 20, cleared on restart). At most two active cases and two concurrent model calls.
- Known gaps: a changed number (15,841 → 51,841) shows as a close match with no explicit number warning, and a dead link reports Source unreachable with no separate dead-link verdict.
- The evaluation view measures quote filtering on the bundled case only. It does not show that the model improved on unseen claims, and must never be presented as if it did.

## Brand Commitments

- Name: **CourtRoom**. Team: 3larpers (Neelava Halder, Anshu Mehta, Darshil Boliwal).
- Voice is a mix: **plain, exact wording for evidence, quote checks and results**. It never overclaims and says "unknown" when something is unknown. **Courtroom framing is reserved for the roles (Prosecutor, Defender, Judge) and the verdict.** The trial metaphor frames the debate. It never dresses up a fact.
- Status labels use the product's terms exactly (Verified, Paraphrased, Not found, Source unreachable; supported, partially supported, unsupported, miscited).

## Evidence on Hand

- Live demo URL and public GitHub repo (`vxatmos08/CourtRoom`).
- Bundled sample case (one real excerpt, one invented quotation, one semantic overclaim, one fabricated citation), the bundled synthetic CSV (`static/sample-index.csv`), and the check reports described in `docs/G1-CHECKS.md` and `docs/G2-CHECKS.md`.
- The identity-invariance regression test (name, gender, religion, disability, age) is a bounded check, not a fairness certification.
- There are no users, testimonials, accuracy benchmarks or held-out evaluations. Do not fabricate any.

## Product Principles

1. **Code before opinion.** What code can check (quote presence, reachability, arithmetic) is checked in code and shown as such. Model argument comes second and cannot override it.
2. **Unknown is an answer.** Missing data is shown as unknown, never filled in or smoothed over.
3. **Show the passage.** A result is credible only when the reviewer can see the matched text, its position and its source.
4. **Narrow, don't just reject.** The goal is a more honest claim, so results should point to what the evidence does support.
5. **Honest demo.** Scripted, sample and live modes are always labeled, and nothing in the showcase implies more than the system does.

## Accessibility & Inclusion

The current UI already commits to keyboard access (skip link, ARIA tabs, focus-visible outlines), 44px targets, live status regions and reduced-motion support. Keep that floor, at WCAG 2.2 AA. Verdict and quote states must never rely on color alone.
