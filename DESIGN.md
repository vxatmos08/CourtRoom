---
name: CourtRoom
description: A citation check drawn as a redline. White sheets on a cool grey desk, marked up in blue and red.
colors:
  desk: "#eef0f3"
  sheet: "#ffffff"
  margin-pane: "#f6f7f9"
  ink: "#14171c"
  ink-2: "#464d5a"
  ink-3: "#596070"
  rule: "#e0e3e8"
  rule-strong: "#c7ccd4"
  edge: "#868e9b"
  blue: "#1f43d6"
  blue-deep: "#16329f"
  blue-wash: "#e8edfc"
  red: "#b8231a"
  red-wash: "#fbebe9"
  green: "#12703f"
  green-wash: "#e5f2ea"
  amber: "#8a5600"
  amber-wash: "#fbf0d9"
typography:
  display:
    fontFamily: "STIX Two Text, Times New Roman, serif"
    fontSize: "clamp(2.75rem, 6.4vw, 5rem)"
    fontWeight: 500
    lineHeight: 0.98
    letterSpacing: "-0.022em"
  headline:
    fontFamily: "STIX Two Text, Times New Roman, serif"
    fontSize: "clamp(2rem, 4vw, 3.25rem)"
    fontWeight: 500
    lineHeight: 1.04
    letterSpacing: "-0.018em"
  title:
    fontFamily: "STIX Two Text, Times New Roman, serif"
    fontSize: "1.375rem"
    fontWeight: 500
    lineHeight: 1.2
  claim:
    fontFamily: "STIX Two Text, Times New Roman, serif"
    fontSize: "clamp(1.1875rem, 1.6vw, 1.375rem)"
    fontWeight: 400
    lineHeight: 1.5
  quote:
    fontFamily: "STIX Two Text, Times New Roman, serif"
    fontSize: "1.0625rem"
    fontWeight: 400
    lineHeight: 1.55
  body:
    fontFamily: "Geist, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "\"ss01\""
  label:
    fontFamily: "Geist, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 500
    lineHeight: 1.2
  mono:
    fontFamily: "Geist Mono, ui-monospace, Cascadia Mono, Consolas, monospace"
    fontSize: "0.8125rem"
    fontWeight: 500
    lineHeight: 1.3
    letterSpacing: "0"
  tally:
    fontFamily: "Geist Mono, ui-monospace, Cascadia Mono, Consolas, monospace"
    fontSize: "1.375rem"
    fontWeight: 500
    lineHeight: 1
    fontFeature: "\"tnum\""
rounded:
  control: "4px"
  sheet: "0px"
spacing:
  s1: "4px"
  s2: "8px"
  s3: "12px"
  s4: "16px"
  s5: "24px"
  s6: "32px"
  s7: "48px"
  s8: "64px"
  s9: "96px"
  s10: "144px"
components:
  button-primary:
    backgroundColor: "{colors.blue}"
    textColor: "{colors.sheet}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "10px 18px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.blue-deep}"
    textColor: "{colors.sheet}"
  button-secondary:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "10px 18px"
    height: "44px"
  button-secondary-hover:
    backgroundColor: "{colors.margin-pane}"
    textColor: "{colors.ink}"
  text-button:
    textColor: "{colors.blue}"
    typography: "{typography.label}"
    height: "44px"
  text-button-hover:
    textColor: "{colors.blue-deep}"
  input:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "10px 12px"
    height: "44px"
  chip:
    textColor: "{colors.ink-2}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "0 14px"
    height: "36px"
  chip-hover:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
  tag-good:
    backgroundColor: "{colors.green-wash}"
    textColor: "{colors.green}"
    typography: "{typography.mono}"
    rounded: "{rounded.control}"
    padding: "2px 9px 2px 7px"
    height: "26px"
  tag-bad:
    backgroundColor: "{colors.red-wash}"
    textColor: "{colors.red}"
    typography: "{typography.mono}"
    rounded: "{rounded.control}"
    padding: "2px 9px 2px 7px"
    height: "26px"
  tag-warn:
    backgroundColor: "{colors.amber-wash}"
    textColor: "{colors.amber}"
    typography: "{typography.mono}"
    rounded: "{rounded.control}"
    padding: "2px 9px 2px 7px"
    height: "26px"
  tag-muted:
    backgroundColor: "{colors.margin-pane}"
    textColor: "{colors.ink-2}"
    typography: "{typography.mono}"
    rounded: "{rounded.control}"
    padding: "2px 9px 2px 7px"
    height: "26px"
  sheet:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sheet}"
  margin-pane:
    backgroundColor: "{colors.margin-pane}"
    padding: "24px"
  comment-balloon:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.control}"
    padding: "12px 16px"
---

# Design System: CourtRoom

## Overview

**Creative North Star: "The Redline"**

A citation check is a tracked-changes review. The AI's claim is the draft, the source is the controlling text, and CourtRoom marks the draft up: struck where the source does not say it, inserted where the source supports a narrower wording, with comments in the margin signed by whoever made them (Code, Prosecutor, Defender, Judge). Every surface is a white document sheet lying on a cool grey desk, set in near-black ink, with redline blue and strike red as the only marking colours.

The system is quiet and exact. Sheets are square, divided by 1px rules, and lifted off the desk by one soft shadow; nothing else floats. Three type voices keep provenance legible: a book serif for whatever a document says, a neutral sans for the interface, and a monospace for anything code measured. State is carried by the form of a mark (a strike, an underline, a wave, dots, a blue wash), and colour only confirms it, so the redline reads in greyscale.

The landing page shows the redline once at full scale (a redlined headline, then a sample brief marked up citation by citation); the workspace applies the same sheet, marks and margin to live results, at working density.

**Key Characteristics:**
- Cool grey desk, white square sheets, one soft lift.
- Blue inserts and acts; red strikes; green and amber speak only for status.
- STIX Two Text for documents, Geist for interface, Geist Mono for measurements.
- Marks carry state; colour confirms.
- Change bars in the left margin of marked-up claims; comment balloons in a right margin pane, signed by author.
- Docket numbers (CR-01, CR-02...) on every claim.
- One authored motion: the strike draws, then the insertion is revealed.

## Colors

A cool, nearly colourless desk-and-paper palette, marked up in two saturated ink colours, with two status colours held in reserve.

### Primary
- **Redline Blue** (blue): insertions (what the source does support), links, the primary action, the selected tab and current-page underline, focus rings, the text caret, the "scripted" provider dot, and evaluation bar fills. Contrast 7.4:1 on the sheet.
- **Redline Blue, Pressed** (blue-deep): hover and pressed state of everything blue; selection text.
- **Kept Passage Wash** (blue-wash): the background of a passage the source really contains (the kept text), and text selection.

### Secondary
- **Strike Red** (red): deletions (claim wording or quotation the source does not contain), Not found and failing verdict tags, over-limit counters, error status text, and a struck wrong number.
- **Strike Wash** (red-wash): background of failing status tags only.

### Tertiary
- **Verified Green** (green) with **Verified Wash** (green-wash): Verified and supported status tags, tally icons, the "ready" provider dot, passing check icons.
- **Unknown Amber** (amber) with **Unknown Wash** (amber-wash): Paraphrased and Source unreachable tags, the wavy and dotted marks, and the scripted-demo notice.

### Neutral
- **Desk Grey** (desk): the page ground behind every sheet, and (at 92% opacity with blur) the sticky top bar.
- **Sheet White** (sheet): document sheets, result cards, inputs, buttons, comment balloons.
- **Margin Pane** (margin-pane): the right-hand comment column of a sheet, secondary button hover, muted tags, reader text field, code blocks, bar tracks.
- **Ink** (ink): headings, claims, body text, change bars, the heavy top rule over procedure and provider lists.
- **Ink, Secondary** (ink-2): supporting prose, comment text, nav links, cited quotations.
- **Ink, Tertiary** (ink-3): meta lines, docket numbers, legends, placeholders, tally labels. 5.5:1 even on the desk.
- **Rule** (rule): the 1px dividers inside and around sheets.
- **Rule, Strong** (rule-strong): list rules, chip and comment-balloon borders, tab baselines.
- **Edge** (edge): the borders of interactive controls (buttons, inputs) at 3.3:1, and the neutral bar fill.

### Named Rules
**The Two Inks Rule.** Blue and red are marking inks. Blue means "the source supports this" or "act here"; red means "the source does not say this". Neither is decoration.

**The Status Reserve Rule.** Green and amber appear only to report a status (a tag, a tally icon, a provider dot, a notice). They never fill a surface or style a heading.

**The Greyscale Test.** Every state must still read with colour removed: the strike, underline, wave, dots, wash, glyph and exact status word do the work.

## Typography

**Display Font:** STIX Two Text (with Times New Roman, serif)
**Body Font:** Geist (with system-ui, Segoe UI, sans-serif)
**Label/Mono Font:** Geist Mono (with ui-monospace, Cascadia Mono, Consolas)

All three are self-hosted WOFF2, latin and latin-ext subsets, `font-display: swap`.

**Character:** A scholarly book serif for the record, a plain grotesk for the tool, and a monospace for the machine. The face tells the reader who is speaking: the document, the interface, or the code that measured it.

### Hierarchy
- **Display** (STIX 500, clamp(2.75rem, 6.4vw, 5rem), 0.98, -0.022em, max 15ch, balanced): the redlined landing headline and, slightly smaller, the closing headline.
- **Headline** (STIX 500, clamp(2rem, 4vw, 3.25rem), 1.04, max 22ch): landing section titles; workspace screen titles run at clamp(1.875rem, 3.6vw, 2.75rem).
- **Title** (STIX 500, 1.375rem, 1.2): sheet, case, desk and panel titles; the landing sample sheet title scales to 2rem.
- **Claim** (STIX 400, clamp(1.1875rem, 1.6vw, 1.375rem), 1.5, max 58ch): the claim under review; 1.1875rem in the workspace.
- **Quote** (STIX italic 400, 1.0625rem, 1.55): cited quotations and source passages; passages in result cards are upright.
- **Body** (Geist 400, 1rem, 1.55, stylistic set ss01): interface prose. Ledes run 1.0625 to 1.25rem at max 60 to 62ch.
- **Label** (Geist 500, 0.9375rem, 1.2): buttons, tabs, chips, nav; form labels at 0.875rem.
- **Mono** (Geist Mono 500, 0.8125rem, 1.3, tracking 0): status tags, docket numbers, URLs, character offsets, comment authors, code. Data labels drop to 0.75rem 400.
- **Tally** (Geist Mono 500, 1.375rem, 1, tabular figures): counts in the case tally; evaluation numerals run to 2rem.

### Named Rules
**The Three Voices Rule.** STIX Two Text is for what a document says (claims, quotes, source text, titles). Geist is for what the interface says. Geist Mono is for what code measured: docket numbers, offsets, URLs, tallies, status tags, comment authors. Never swap them for effect.

**The Sentence Case Rule.** No uppercase, no tracked-out labels. Mono labels sit at zero letter-spacing in sentence case.

## Layout

A single centred column (`min(1200px, 100% - 2 × clamp(16px, 4vw, 48px))`) on a 4px-based spacing scale (4, 8, 12, 16, 24, 32, 48, 64, 96, 144). Landing sections are separated by 96px of padding and a 1px rule; the closing section ends on 144px.

Two-part content uses an asymmetric split, never equal halves: 5fr / 6fr on the landing (procedure steps, rules, sources, API), 5fr / 7fr in the workspace (evidence desk left, case file right), 7fr / 5fr on evaluation screens. A marked-up claim is a row of two columns: the claim text (flexible) and a margin pane of comments (260 to 340px on the landing, 220 to 280px in the workspace). Claim text carries a left gutter of 36 to 72px that holds the change bar.

The workspace case file is sticky (top 80px, max height 100vh - 96px) with its own sticky head. The top bar is sticky at 64px.

Responsive: below 1180px workspace claim rows stack, the margin pane dropping beneath the claim with a top rule; below 960px the workspace splits collapse to one column and the case file stops sticking; below 900px landing rows and splits stack; below 720px optional nav links hide; below 640px the provider badge hides; below 560px the search row stacks and its button goes full width. Every interactive target is at least 44px tall (chips 36px, details summaries 32px).

## Elevation & Depth

Almost flat. Depth is one idea: a sheet of paper lying on a desk. Sheets, the search box, the landing result card and the code sample carry a single soft lift; everything else separates by 1px rules and the step from desk grey to white to margin pane.

### Shadow Vocabulary
- **Sheet lift** (`box-shadow: 0 1px 1px rgb(20 23 28 / 4%), 0 12px 32px -16px rgb(20 23 28 / 18%)`): document sheets, the search box, the landing result card and code figure.
- **Focus ring on the search box** (`box-shadow: var(--lift), 0 0 0 1px var(--blue)`): workspace search box with focus inside.
- **Active underline** (`box-shadow: inset 0 -2px 0 var(--blue)`): selected tab and current page in nav. A rule, not a lift.

### Named Rules
**The One Lift Rule.** Only a sheet lifts off the desk, and always by the same shadow. Comment balloons, chips, tags and cards inside a sheet stay flat with a 1px border.

## Shapes

Square paper, softened controls. Sheets, result cards, claim rows and code blocks have square corners. Interactive controls and small marks of authorship (buttons, inputs, the search box, chips, tags, comment balloons, notices, the provider badge) share one 4px radius. Circles appear only where the object is a dot or a counter: provider status dots, phase step counters, and the switch track and knob. Borders are 1px throughout; the only 2px lines are change bars, focus outlines and the active underline. Icons are 16px stroked line glyphs (check, cross, question, approx, arrow, external) from one sprite, 1.5 to 1.75 stroke, round caps.

## Components

### Buttons
Plain and firm: a white slab with an edge border, or solid blue for the one primary action in view.
- **Shape:** gently rounded (4px), min height 44px, padding 10px 18px, Geist 500 0.9375rem, optional 16px trailing icon.
- **Primary:** blue fill and border, white text. Hover: blue-deep.
- **Secondary:** sheet fill, edge border, ink text. Hover: margin-pane fill, ink-2 border.
- **Text button:** blue underlined text, no box, 44px tall. Hover: blue-deep, 2px underline.
- **Disabled:** 50% opacity, not-allowed cursor. Transitions are 160ms on colour, background and border only.

### Chips
- **Style:** transparent, 1px rule-strong border, 4px radius, 36px tall, ink-2 Geist 0.9375rem. Used for preset questions in the workspace.
- **State:** hover fills sheet white, border goes ink-2, text goes ink.

### Status Tags
- **Style:** inline glyph + the product's exact status word + colour, never colour alone. Geist Mono 500 0.8125rem, 1px border in currentColor, 4px radius, 26px tall.
- **Variants:** good (green on green-wash), bad (red on red-wash), warn (amber on amber-wash), muted (ink-2 on margin-pane). Glyphs: check, cross, question (unreachable), approx (paraphrased).

### Cards / Containers
- **Sheet:** white, square, 1px rule border, sheet lift. Head and foot bands padded 24px by clamp(20px, 4vw, 56px), divided by rules.
- **Result card:** white, square, 1px rule border; flat in the workspace list, lifted when shown alone on the landing. Host in mono, title in STIX blue, passage in STIX with the kept text in a blue wash.
- **Margin pane:** margin-pane grey column, 1px rule on its left, 16 to 24px padding, stacking comment balloons with 8 to 12px gaps.

### Inputs / Fields
- **Style:** sheet white, 1px edge border, 4px radius, 44px min height, padding 10px 12px, Geist 1rem. Placeholder in ink-3. Caret blue.
- **Focus:** 2px blue outline at 0 offset and a blue border.
- **Search box:** a sheet-white panel (rule-strong border, 4px radius, sheet lift, max 880px on the landing, full width in the workspace) holding a borderless 1.125rem textarea, with a ruled action row below for the hint and the primary button. Focus inside turns the border blue.

### Navigation
- **Top bar:** sticky, desk grey at 92% with a 10px blur, 1px rule beneath, 64px tall. Wordmark (24px mark + "CourtRoom" in Geist 600 1.125rem) left; links right.
- **Links:** ink-2 Geist 0.9375rem, 44px tall, 4px radius; hover ink on a 5% ink tint; current page ink with a 2px blue underline and square corners.
- **Tabs:** Geist 500 0.9375rem on a rule-strong baseline; selected is ink with a 2px blue underline.

### Redline Marks (signature)
The vocabulary of the whole product. Each mark is a form first, a colour second.
- **Deletion:** red text with a 0.09em strike drawn at 57% height (thinner, 0.065em, at display size). Claim wording or a quotation the source does not contain.
- **Insertion:** blue text with a double underline (0.06em at 0.16em offset, skip-ink off; thinned to 0.035em at 0.1em on display headlines). What the source actually says. The double rule keeps an insertion from reading as a link; links keep a single underline.
- **Wave:** amber wavy underline. Paraphrased: similar wording only.
- **Dots:** amber dotted underline. A source address that could not be read.
- **Kept:** blue-wash background, ink text. A passage found verbatim in the source.
Marks clone their decoration across line breaks. Every strike, insertion and dotted address carries a visually hidden spoken label ("Struck: ", "Inserted: ", "Unreadable source: ") so the state survives a screen reader as well as greyscale.

### Marked-up Claim (signature)
A claim row on a sheet: a mono docket number (CR-01, CR-02...) above the claim in STIX, the cited quotation in STIX italic below, and the margin pane to the right. A 2px ink change bar runs in the left margin only when the claim was marked up (missing quote, stretched claim, unreachable source, or any verdict other than supported); an unchanged claim has no bar.

### Comment Balloon (signature)
A white 4px-rounded box with a rule-strong border in the margin pane. Its first line is the author in mono: Code, Prosecutor, Defender or Judge. Code always comments first; a status tag leads the comment when the author is reporting a status. Text in ink-2 at 0.875 to 0.9375rem.

### Review Phases
A mono list of named steps (Reading sources, Checking quotes, Arguing, Ruling), each with an 18px circled counter. Done steps go ink with a white check on an ink disc; the current step goes blue.

### Motion
One authored motion, on the landing: in the headline and on each claim of the sample sheet, the strike draws left to right (background-size, 520 to 560ms, ease-out `cubic-bezier(0.16, 1, 0.3, 1)`), then the insertion is revealed left to right (clip-path, 620 to 700ms, starting ~420 to 700ms in). Content is fully marked before JavaScript runs; reduced motion and the `?still` query skip the motion entirely. Interface transitions are limited to 160 to 180ms colour and switch-knob changes.

## Do's and Don'ts

### Do:
- **Do** lay every document surface as a white square sheet on the desk grey, lifted by the one sheet shadow.
- **Do** draw state as a mark (strike, double underline, wave, dots, wash) and let colour confirm it; check every state in greyscale, and give each strike, insertion and dotted address its hidden spoken label.
- **Do** pair every status colour with its glyph and the product's exact status word (Checks out, Problem, Case not found, Check by hand, Checking quotes; supported, partially supported, unsupported, miscited).
- **Do** set claims, quotes and source text in STIX Two Text, interface in Geist, and every measured value (dockets, offsets, URLs, tallies, tags, authors) in Geist Mono.
- **Do** give every claim a CR-NN docket number and sign every margin comment with its author.
- **Do** draw a change bar only beside a claim that was marked up.
- **Do** keep one primary blue button per view and 44px targets.
- **Do** keep the redline reveal the only authored motion, and keep it skippable by reduced motion and `?still`.

### Don't:
- **Don't** use green or amber outside a status report, or blue and red as decoration.
- **Don't** round sheets or cards; the 4px radius is for controls, tags and comment balloons.
- **Don't** add shadows beyond the sheet lift, or lift anything that sits inside a sheet.
- **Don't** set uppercase or letter-spaced labels; mono stays sentence case at zero tracking.
- **Don't** put interface chrome in the serif or document text in the sans.
- **Don't** show a change bar on an unchanged claim, or a status by colour alone.
- **Don't** mark an insertion with a single underline; single underlines belong to links.
