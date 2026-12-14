# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **People who sign, file or read a legal brief.** Lawyers and paralegals checking a draft before it goes out (especially sections an AI tool helped write), clerks and chambers checking a filing before relying on it, and law students and clinics checking memos and moot briefs. They have a brief and need to know, before it matters, whether every case it cites is real, correctly named and dated, and accurately quoted.
- **Developers of legal drafting tools and AI agents.** The JSON API (`/api/briefs/check`, `/quotes`, `/extract`, `/argue`) runs the same checks inside a document workflow.

A secondary audience is people evaluating CourtRoom as a portfolio piece (recruiters, interviewers, buildathon judges), who arrive through the live demo and spend about a minute on it.

## Product Purpose

CourtRoom checks every case citation in a brief against CourtListener (Free Law Project's public case-law database). Four checks run in code for each citation: the case exists at that volume, reporter and page; the name matches the case reported there; the year matches the decision date; and quoted words appear in the opinion. On request, a Prosecutor, a Defender and a Judge argue whether the opinion supports the sentence it is cited for.

Success means a reviewer catches an invented case, a real citation under the wrong name, a wrong year or a misquotation before the brief is filed, as in *Mata v. Avianca* (S.D.N.Y. 2023), where lawyers were sanctioned for six invented cases.

## Positioning

The four checks are deterministic code, not model judgment, and code constrains any argued ruling: a quotation not in the opinion locks the ruling to Miscited, a near-quotation is never a verified one, and partial context caps confidence. "Not in CourtListener" is never presented as proof a case is fake, and Westlaw/Lexis numbers are flagged for a manual check rather than called invented.

## Operating Context

- Built at RTY Buildathon #2 (team 3larpers), continued as a portfolio showcase and a usable tool.
- Live demo on Vercel. Needs `COURTLISTENER_API_TOKEN`; the hosted demo drops model keys, so argued review is off there. CourtListener allows 5 general API requests a minute per token, so quotations are checked one citation at a time after the lookup, reading the lead opinion first.
- Input: pasted text up to 64,000 characters, or a PDF, Word (.docx, including footnotes) or text upload up to 3 MB. Nothing is stored.
- Output: a report with one marked-up card per citation and a Markdown download.

## Capabilities and Constraints

- Citation verdicts: **Checks out**, **Problem**, **Case not found**, **Check by hand** (shown as Checking quotes while quotations are pending).
- Quote results: found, close but not exact, not in the opinion, not checked (opinion unreadable or rate-limited; never reported as not found).
- Argued rulings: supported, partially supported, unsupported, miscited.
- Limits: US case law only; statutes, law reviews, id. and supra are not checked; no OCR for scanned PDFs; name matching is word-based; quotation matching is lexical.

## Brand Commitments

- Name: **CourtRoom**. Team: 3larpers (Neelava Halder, Anshu Mehta, Darshil Boliwal).
- Voice: plain and exact for checks and results, never overclaiming, never legal advice. Courtroom framing is reserved for the Prosecutor, Defender and Judge.

## Evidence on Hand

- Live demo URL and public GitHub repo (`vxatmos08/CourtRoom`).
- A recorded sample brief (`app/sample_brief.json`, from `scripts/sample_brief.txt`) mixing real Supreme Court citations with citations the *Mata* court found invented; results recorded from CourtListener on 14 December 2026.
- There are no users, testimonials or accuracy benchmarks. Do not fabricate any.

## Product Principles

1. **Code before opinion.** What code can check is checked in code and shown as such. Argument comes second and cannot override it.
2. **Not found is not fake.** Absence from one database is reported as exactly that.
3. **Show the record.** Every finding names the case actually at the citation and links to the opinion.
4. **Honest demo.** Recorded, live and unavailable modes are always labeled.

## Accessibility & Inclusion

WCAG 2.2 AA floor: keyboard access, skip link, focus-visible outlines, 44px targets, live status regions, reduced-motion support. Redline marks carry visually hidden spoken labels and never rely on colour alone.
