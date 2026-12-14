---
version: 1
slug: "static-index-html"
primary_target: "static/index.html"
related_targets: ["static/app.html"]
---

# Surface brief: CourtRoom landing (/) and workspace (/app)

Scope: `/` is Persuade (landing page that explains the product, then shows it). `/app` is Operate (the working tool, search-first). One world across both.

Audience: people checking AI-written reports before they publish or submit (students, researchers, analysts, editors); developers wiring the API into agents; portfolio visitors who give it a minute.
Job: understand in one viewport that CourtRoom checks whether a source really says a quote and whether it supports the claim, then try it.
Action: ask a research question or paste an AI answer (working input on the landing, hands off to /app), or run the sample case.
Proof: the bundled sample case (one real Ioannidis excerpt, one invented quote, one overclaim, one fabricated DOI), rendered as a redline. No users, benchmarks or testimonials exist; invent none.
Constraints: PRODUCT.md status terms verbatim; scripted/sample/live always labeled; WCAG 2.2 AA; states never by colour alone.

## Direction contract

THESIS: A citation check is a redline. The claim is the draft; the source is the controlling text; CourtRoom marks the draft up: struck where the source does not say it, inserted where the source supports a narrower wording, with margin comments signed by Code, Prosecutor, Defender and Judge. Refuses the category default of headline + screenshot + three feature cards.

OWN-WORLD: White document sheets on a cool grey desk (#eef0f3), near-black ink. Redline blue (insertions, what the source supports, the primary action) and strike red (deletions, not found). Verified green and unknown amber only for status. STIX Two Text for anything a document says (claims, quotes, source text); Geist for interface; Geist Mono for what code measured (URLs, offsets, docket numbers CR-01). Change bars in the left page margin, comment balloons in a right gutter with author tags. Square sheets, 1px rules, no shadows except the sheet's single soft lift off the desk.

STORY: Visitor reads a tagline that is itself redlined (~~Trust~~ Put your citations on trial), sees one AI answer marked up claim by claim, learns the two questions are kept apart (code, then debate), sees the sources (Exa, OpenAlex, Crossref) and the API, then searches or runs the sample.

FIRST VIEWPORT: Top bar (wordmark, How it works, For agents, GitHub, Open app). Left-aligned redlined headline at display scale across ~9 columns; one-line explanation; the working search field full measure with primary button "Check sources" and secondary "Run the sample case". The redlined sample sheet begins inside the fold, its first claim and margin comment visible.

FORM: Redline / tracked changes. Position 1 on my ordered list (chosen as IMPECCABLE'S PICK over the assigned highlighter printout). Raises kept: state drawn as mark form (strike, double underline, wavy, dotted), not hue alone; docket numbers on every claim; one claim in focus at a time; named review phases. seed:a56989c572f95c47. Signature interaction: on reveal, each claim's deletion strike draws left to right, then the insertion types in.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

Unresolved: whether the hosted demo should spend the owner's Exa credits (enabled only when EXA_API_KEY is set on Vercel).
