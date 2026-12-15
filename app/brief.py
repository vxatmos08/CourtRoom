"""Check every case citation in a brief: does the case exist, is it named right, is the year right,
and are the quoted words in the opinion. All checks run in code; nothing here asks a model."""
import asyncio
import re
import time
from datetime import datetime, timezone

from app.courtlistener import BASE, REQUEST_SECONDS, CourtListener, CourtListenerError, opinion_ids
from app.models import (BriefReport, BriefSummary, CaseMatch, CitationReport, FetchResult, FetchStatus, NameCheck,
                        QuoteCheck, QuoteResult, YearCheck)
from app.verifier import verify_quote

MAX_OPINIONS = 12
REQUEST_BUDGET = 90  # seconds one API request may spend on CourtListener: Vercel stops functions at 120
PROPOSITION_WINDOW = 1200
PROPRIETARY = re.compile(r'\b(?:WL|LEXIS|U\.S\. Dist\. LEXIS|U\.S\. App\. LEXIS)\b')
GAP = re.compile(r'^[\s,;]*(?:at\s+)?(?:\d[\d\s,\-–—n.]*)?[\s,]*$')
YEAR = re.compile(r'^(?:,?\s*(?:at\s+)?\d[\d\s,\-–—n.]*)?\s*\(([^()]{0,80}?)((?:1[6-9]|20)\d\d)\)')
QUOTE = re.compile(r'[“"]([^“”"]{12,1500}?)[”"]')
ELLIPSIS = re.compile(r'\s*(?:\.\s?\.\s?\.(?:\s?\.)?|…)\s*')
VERSUS = re.compile(r'\s+v(?:s)?\.?\s+')
STRING_CITE = re.compile(r'^[\s,]*(?:at\s+)?(?:\d[\d\s,\-–—n.]*)?(?:\([^()]*\))?[\s,]*;')
RESIDUE = re.compile(r'^[\s,;.]*(?:at\s+)?(?:\d[\d\s,\-–—n.]*)?(?:\([^()]*\))?[\s,;.]*')  # the pin cite and parenthetical of the previous citation
# What follows a citation: pin cite, then up to three parentheticals (year, court, explanation), one nesting level deep.
TAIL = re.compile(r'^[\s,]*(?:at\s+)?(?:\d[\d\s,\-–—n]*)?\s*((?:\((?:[^()]|\([^()]*\))*\)\s*){0,3})')
SHORT_FORM = re.compile(r'\b(?:[Ii]d\.|[Ii]bid\.|supra)(?:,?\s*(?:at\s+)?\d[\d\s,\-–—]*)?')
BRACKET = re.compile(r'\[([^\[\]]*)\]')
SENTENCE_WORDS = {'act', 'code', 'section', 'clause', 'amendment', 'statute', 'rule', 'law', 'court', 'claim', 'claims',
                  'here', 'there', 'case', 'it', 'this', 'so', 'too', 'well', 'again', 'below', 'above', 'trial'}
SPECIAL = re.compile(r'(?:^|\s)((?:In re|Ex parte|In the Matter of|Matter of)\s+[^,;()]{2,120})$')
CONNECTORS = {'of', 'the', 'and', '&', 'de', 'del', 'la', 'van', 'von', 'ex', 'rel.', 'for', 'on', 'to', 'du', 'des'}
LEADING = {'the', 'in', 'see', 'as', 'under', 'accord', 'cf.', 'but', 'and', 'also', 'this', 'that', 'here', 'because',
           'when', 'where', 'since', 'following', 'similarly', 'likewise', 'moreover', 'e.g.,', 'compare', 'quoting',
           'citing', 'contra', 'see,', 'thus', 'therefore', 'indeed', 'further', 'further,', 'courts', 'court'}
GENERIC = {'inc', 'co', 'corp', 'corporation', 'company', 'ltd', 'llc', 'lp', 'llp', 'plc', 'na', 'the', 'of', 'and',
           'in', 're', 'ex', 'rel', 'et', 'al', 'v', 'vs', 'for', 'on', 'to', 'de', 'la', 'del', 'city', 'county', 'state',
           'states', 'united', 'dept', 'department', 'board', 'bd', 'assn', 'association', 'intl', 'international', 'natl',
           'national', 'us', 'usa', 'america', 'american', 'estate', 'people', 'commonwealth', 'matter', 'parte', 'llc',
           'group', 'holdings', 'services', 'system', 'systems', 'inc.', 'incorporated', 'limited', 'mr', 'ms', 'dr'}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def significant(name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", name.lower().replace("'", '').replace('’', ''))
    return {word for word in words if len(word) > 1 and word not in GENERIC}


def cited_name(text: str, floor: int, start: int) -> str | None:
    """The case name written just before a citation, e.g. 'Zicherman v. Korean Air Lines Co.'."""
    segment = re.sub(r'[*_]', '', text[floor:start]).rstrip().rstrip(',').rstrip()
    special = SPECIAL.search(segment)
    versus = list(VERSUS.finditer(segment))
    if not versus:
        return special.group(1).strip() if special else None
    split = versus[-1]
    defendant = segment[split.end():].strip()
    if not defendant or len(defendant) > 160 or re.search(r'[;()]|\.\s+[A-Z][a-z]+\s', defendant):
        return special.group(1).strip() if special else None
    kept = []
    for token in reversed(segment[:split.start()].split()):
        lower = token.lower()
        if any(mark in token for mark in '()[]:;'):
            break
        if token.endswith('.') and token.count('.') == 1 and (
                len(token) > 6 or token[:-1].isdigit() or token[:-1].lower() in SENTENCE_WORDS):
            break  # a sentence ends here, e.g. 'Airlines.', 'Section 2.' or 'the Act.'
        if token[0].isupper() or token[0].isdigit() or lower in CONNECTORS or token == '&':
            kept.append(token)
            continue
        break
    kept.reverse()
    while kept and (kept[0].lower() in LEADING or kept[0].lower() in CONNECTORS):
        if kept[0] == 'In' and len(kept) > 1 and kept[1] == 're':
            break
        kept.pop(0)
    if not kept:
        return None
    return f"{' '.join(kept)} v. {defendant}"


def sentence(text: str) -> str:
    return text if text.endswith('.') else text + '.'


def check_name(name: str | None, match: CaseMatch | None, extra_names: list[str]) -> NameCheck:
    if match is None:
        return NameCheck(verdict='NOT CHECKED', cited_name=name, explanation='No case to compare the name against.')
    if not name:
        return NameCheck(verdict='NO NAME', explanation='No case name found right before this citation, so the name was not compared.')
    official = set().union(*(significant(item) for item in [match.case_name, *extra_names]))
    parties = [part for part in VERSUS.split(re.sub(r'^(?:In re|Ex parte|In the Matter of|Matter of)\s+', '', name))]
    checked = [significant(party) for party in parties]
    missing = [party for party, words in zip(parties, checked) if words and not words & official]
    if not any(checked):
        return NameCheck(verdict='NO NAME', cited_name=name, explanation='The cited name has no distinctive words to compare.')
    if missing:
        return NameCheck(verdict='MISMATCH', cited_name=name,
                         explanation=sentence(f'The brief names {name}; the case at this citation is {match.case_name}'))
    return NameCheck(verdict='MATCH', cited_name=name, explanation=sentence(f'The citation belongs to {match.case_name}'))


def cited_year(text: str, end: int) -> int | None:
    found = YEAR.match(text[end:end + 140])
    return int(found.group(2)) if found else None


def check_year(year: int | None, match: CaseMatch | None) -> YearCheck:
    if match is None:
        return YearCheck(verdict='NOT CHECKED', cited_year=year)
    case_year = int(match.date_filed[:4]) if match.date_filed and match.date_filed[:4].isdigit() else None
    if year is None or case_year is None:
        return YearCheck(verdict='NO YEAR', cited_year=year, case_year=case_year)
    return YearCheck(verdict='MATCH' if year == case_year else 'MISMATCH', cited_year=year, case_year=case_year)


def quotes_in(proposition: str) -> list[str]:
    found = []
    for match in QUOTE.finditer(proposition):
        quote = match.group(1).strip()
        if len(quote.split()) >= 4 and quote not in found:
            found.append(quote)
    return found[:6]


def bracketed(match: re.Match) -> str:
    # '[T]he' changes only a letter's case: keep the letter. '[courts]' replaces words: treat it like an ellipsis.
    inner = match.group(1)
    return inner if len(inner) <= 1 else ' … '


def check_quote(quote: str, opinion: FetchResult) -> QuoteResult:
    # Brackets mark the brief writer's alterations and ellipses mark omissions: check each kept piece.
    quote = ' '.join(quote.split())[:1500]
    pieces = [piece for piece in ELLIPSIS.split(BRACKET.sub(bracketed, quote)) if len(piece.split()) >= 3]
    results = [verify_quote(piece, opinion) for piece in pieces or [quote.replace('[', '').replace(']', '')]]
    for verdict in ('SOURCE UNREACHABLE', 'NOT FOUND', 'PARAPHRASED'):
        worst = next((result for result in results if result.verdict == verdict), None)
        if worst:
            return worst
    return results[0]


def case_match(cluster: dict) -> CaseMatch:
    cluster_id = int(cluster.get('id') or 0)
    citations = []
    for item in cluster.get('citations') or []:
        if isinstance(item, dict) and item.get('volume') and item.get('reporter') and item.get('page'):
            citations.append(f"{item['volume']} {item['reporter']} {item['page']}")
    return CaseMatch(cluster_id=cluster_id, case_name=str(cluster.get('case_name') or 'Unnamed case'),
                     date_filed=cluster.get('date_filed'), citations=citations[:6], opinion_ids=opinion_ids(cluster),
                     url=BASE + (cluster.get('absolute_url') or f'/opinion/{cluster_id}/'))


def other_names(cluster: dict) -> list[str]:
    return [str(cluster[key]) for key in ('case_name_full', 'case_name_short') if cluster.get(key)]


def groups_of(items: list[dict], text: str) -> list[list[int]]:
    """Parallel citations ('516 U.S. 217, 116 S. Ct. 629') share one case name and one parenthetical."""
    groups: list[list[int]] = []
    for index, item in enumerate(items):
        if groups:
            previous = items[groups[-1][-1]]
            gap = text[previous['end_index']:item['start_index']]
            if len(gap) <= 80 and GAP.match(gap):  # a pin cite and a comma: short. Long gaps skip the regex.
                groups[-1].append(index)
                continue
        groups.append([index])
    return groups


def lookup_status(item: dict) -> str:
    status = item.get('status')
    return {200: 'FOUND', 300: 'AMBIGUOUS', 404: 'NOT FOUND', 400: 'UNKNOWN REPORTER'}.get(status, 'NOT CHECKED')


def summarize(citations: list[CitationReport]) -> BriefSummary:
    primary = [item for item in citations if not item.parallel_of]
    count = lambda verdict: sum(item.verdict == verdict for item in primary)
    return BriefSummary(total=len(primary), checks_out=count('CHECKS OUT'), problem=count('PROBLEM'),
                        not_found=count('NOT FOUND'), needs_review=count('NEEDS REVIEW'), checking=count('CHECKING'))


def decide(report: CitationReport, proprietary: bool) -> tuple[str, list[str]]:
    reasons = []
    if report.lookup == 'NOT FOUND':
        if proprietary:
            return 'NEEDS REVIEW', ['Westlaw and Lexis numbers are proprietary. CourtListener cannot confirm them; check this one by hand.']
        return 'NOT FOUND', ['No case at this citation in CourtListener. Most published US opinions are there, but not all: '
                             'confirm in Westlaw or Lexis before you rely on it.']
    if report.lookup == 'UNKNOWN REPORTER':
        return 'NEEDS REVIEW', ['CourtListener does not recognise this reporter, so the citation was not checked.']
    if report.lookup == 'NOT CHECKED':
        return 'NEEDS REVIEW', [report.lookup_detail or 'This citation was not looked up.']
    if report.case is None:
        names = '; '.join(match.case_name for match in report.matches[:3])
        return 'NEEDS REVIEW', [f'Several different cases share this citation ({names}), and the cited name does not '
                                'pick out one of them. Check which one you mean.']
    if report.name_check.verdict == 'MISMATCH':
        reasons.append(report.name_check.explanation)
    if report.year_check.verdict == 'MISMATCH':
        reasons.append(f'The brief gives {report.year_check.cited_year}; the case was decided in {report.year_check.case_year}.')
    for check in report.quotes:
        if check.result.verdict == 'NOT FOUND':
            reasons.append(f'Not in the opinion: “{check.quote}”')
    if reasons:
        return 'PROBLEM', reasons
    review = []
    for check in report.quotes:
        if check.result.verdict == 'PARAPHRASED':
            passage = ' '.join((check.result.matched_passage or '').split())
            review.append('A quotation is close to the opinion but not exact. ' +
                          (f'The opinion reads: “{passage[:400]}”' if passage else 'Compare the wording.'))
        if check.result.verdict == 'SOURCE UNREACHABLE':
            review.append(f'The quotation was not checked: {report.opinion_detail or "the opinion text could not be read."}')
    if review:
        return 'NEEDS REVIEW', list(dict.fromkeys(review))
    found = [sentence(f'{report.case.case_name} exists at this citation')]
    if report.name_check.verdict == 'MATCH':
        found.append('The case name matches.')
    if report.year_check.verdict == 'MATCH':
        found.append('The year matches.')
    if report.quotes:
        found.append('Every quotation appears in the opinion.')
    return 'CHECKS OUT', found


def finish(report: CitationReport) -> CitationReport:
    if report.verdict == 'PROBLEM' and report.parallel_of:
        return report
    report.verdict, report.reasons = decide(report, bool(PROPRIETARY.search(' '.join([report.citation, *report.normalized]))))
    if report.pending_quotes and report.verdict == 'CHECKS OUT':
        report.verdict, report.reasons = 'CHECKING', ['Checking the quotations against the opinion.']
    return report


async def check_quotes(report: CitationReport, courtlistener: CourtListener, deadline: float | None = None) -> CitationReport:
    """Check a citation's pending quotations: the lead opinion first, then concurrences and dissents only if needed."""
    deadline = deadline or time.monotonic() + REQUEST_BUDGET
    quotes = report.pending_quotes
    if not quotes or not report.case:
        report.pending_quotes = []
        return finish(report)
    texts, detail = [], ''
    checks: list[QuoteCheck] = []
    for index, opinion in enumerate(report.case.opinion_ids):
        if index and time.monotonic() > deadline - REQUEST_SECONDS:
            detail = 'Only some of the opinions were read in time.'
            break
        try:
            text = await courtlistener.opinion(opinion, deadline)
        except CourtListenerError as exc:
            detail = str(exc)
            break
        if text:
            texts.append(text)
        joined = FetchResult(requested=report.case.url, url=report.case.url, status=FetchStatus.OK if texts else FetchStatus.EMPTY,
                             text='\n\n'.join(texts), detail='')
        checks = [QuoteCheck(quote=quote, result=await asyncio.to_thread(check_quote, quote, joined)) for quote in quotes]
        if all(check.result.verdict == 'VERIFIED' for check in checks):
            break
    read = len(texts)
    if not read:
        unread = FetchResult(requested=report.case.url, url=report.case.url, status=FetchStatus.UNREACHABLE,
                             detail=detail or 'CourtListener holds no text for this opinion.')
        checks = [QuoteCheck(quote=quote, result=await asyncio.to_thread(check_quote, quote, unread)) for quote in quotes]
    elif detail and any(check.result.verdict == 'NOT FOUND' for check in checks):
        # Not found in the part we read is not the same as not in the opinion.
        checks = [check if check.result.verdict != 'NOT FOUND' else QuoteCheck(quote=check.quote, result=check_quote(
            check.quote, FetchResult(requested='', url='', status=FetchStatus.UNREACHABLE, detail=detail))) for check in checks]
    report.quotes = checks
    report.opinion_detail = (detail or 'CourtListener holds no text for this opinion.') if not read else (
        'Checked the lead opinion.' if read == 1 else f'Checked {read} opinions in this case (lead, concurrences and dissents).')
    if detail and read:
        report.opinion_detail += ' ' + detail
    report.pending_quotes = []
    return finish(report)


def sentence_end(text: str) -> int:
    """Where the sentence that `text` continues ends: a period, ? or ! outside quotation marks, before a capital."""
    inside = False
    for index, char in enumerate(text):
        if char in '“”"':
            inside = (not inside) if char == '"' else char == '“'
            if not inside and index and text[index - 1] in '.!?' and (index + 1 == len(text) or text[index + 1].isspace()):
                return index + 1
            continue
        if char in '.!?' and not inside:
            after = text[index + 1:index + 3]
            word = re.findall(r'[A-Za-z.]+$', text[:index])
            if word and (len(word[0]) == 1 or word[0].lower() in {'v', 'e.g', 'i.e', 'u.s', 'co', 'inc', 'corp', 'no', 'id'}):
                continue
            if not after.strip() or (after[0].isspace() and after.strip()[:1].isupper()):
                return index + 1
    return len(text)


def choose(name: str | None, year: int | None, matches: list[CaseMatch], raw: list[dict]) -> CaseMatch | None:
    """Pick the case for an ambiguous citation. CourtListener sometimes holds two records of one case; those are
    the same case, so pick one, preferring the record whose year matches the brief."""
    named = [match for match, cluster in zip(matches, raw) if check_name(name, match, other_names(cluster)).verdict == 'MATCH']
    pool = named or (matches if len({' '.join(sorted(significant(m.case_name))) for m in matches}) == 1 else [])
    if not pool:
        return None
    if len({' '.join(sorted(significant(m.case_name))) for m in pool}) > 1:
        return None  # different cases both fit the cited name
    dated = [match for match in pool if check_year(year, match).verdict == 'MATCH']
    return (dated or pool)[0]


async def check_brief(text: str, courtlistener: CourtListener, defer_quotes: bool = False) -> BriefReport:
    deadline = time.monotonic() + REQUEST_BUDGET
    items = sorted((item for item in await courtlistener.lookup(text, deadline)
                    if isinstance(item.get('start_index'), int) and isinstance(item.get('end_index'), int)),
                   key=lambda item: item['start_index'])
    warnings = []
    if not items:
        warnings.append('No case citations were found. Statutes, law reviews, id. and supra citations are not checked.')
    short_forms = len(SHORT_FORM.findall(text))
    if items and short_forms:
        warnings.append(f'{short_forms} short-form citation{"s" if short_forms != 1 else ""} (id., supra) '
                        'were not looked up. A quotation just before an id. is checked against the case it refers to.')
    reports: list[CitationReport] = []
    clusters: dict[int, dict] = {}
    quoted: dict[str, list[str]] = {}  # report id -> quotations offered for it
    floor = 0
    previous = ''
    last_primary: CitationReport | None = None
    groups = groups_of(items, text)

    def offer(report: CitationReport | None, quotes: list[str]):
        if report is not None and quotes:
            found = quoted.setdefault(report.id, [])
            found.extend(quote for quote in quotes if quote not in found)

    for number, group in enumerate(groups):
        first, last = items[group[0]], items[group[-1]]
        paragraph = text.rfind('\n\n', 0, first['start_index'])
        lower = max(floor, paragraph + 2 if paragraph >= 0 else 0, first['start_index'] - PROPOSITION_WINDOW)
        name = cited_name(text, lower, first['start_index'])
        name_start = text.rfind(name.split(' v. ')[0], lower, first['start_index']) if name else -1
        raw = text[lower:name_start if name_start > lower else first['start_index']]
        shorts = list(SHORT_FORM.finditer(raw))
        if shorts:
            # 'Id.' points back to the last case: what comes before it is offered for that case, not this one.
            offer(last_primary, quotes_in(raw[:shorts[-1].start()]))
            raw = raw[shorts[-1].end():]
        proposition = RESIDUE.sub('', raw).strip()
        inherited = (not shorts and bool(previous) and lower == floor and bool(STRING_CITE.match(raw))
                     and len(proposition.split()) < 3)
        if inherited:
            proposition = previous  # a string cite: every case in it is offered for the same sentence
        previous = proposition
        year = cited_year(text, last['end_index'])
        primary: CitationReport | None = None
        for position, index in enumerate(group):
            item = items[index]
            status = lookup_status(item)
            found = [cluster for cluster in item.get('clusters') or [] if isinstance(cluster, dict) and cluster.get('id')]
            for cluster in found:
                clusters[int(cluster['id'])] = cluster
            matches = [case_match(cluster) for cluster in found]
            chosen = None
            if status == 'FOUND' and matches:
                chosen = matches[0]
            elif status == 'AMBIGUOUS':
                chosen = choose(name, year, matches, found)
            cluster = clusters.get(chosen.cluster_id) if chosen else None
            report = CitationReport(
                id=f'C{len(reports) + 1}', citation=str(item.get('citation') or text[item['start_index']:item['end_index']]),
                normalized=[str(value) for value in item.get('normalized_citations') or []][:4],
                start=item['start_index'], end=item['end_index'], proposition=proposition[-1500:],
                lookup=status, lookup_detail=str(item.get('error_message') or ''), matches=matches[:5], case=chosen,
                name_check=check_name(name, chosen, other_names(cluster) if cluster else []),
                year_check=check_year(year, chosen), verdict='NEEDS REVIEW')
            if primary is None and (chosen or position == len(group) - 1):
                primary = report
            reports.append(report)
        for index in group:
            report = reports[len(reports) - len(group) + group.index(index)]
            if report is not primary:
                report.parallel_of = primary.id
                if primary.case and report.case and report.case.cluster_id != primary.case.cluster_id:
                    report.verdict, report.reasons = 'PROBLEM', [
                        f'This parallel citation points to {report.case.case_name}, not {primary.case.case_name}.']
        if not inherited:
            offer(primary, quotes_in(proposition))  # a quotation before a citation belongs to it
        # What follows: an explanatory parenthetical, or the rest of a sentence the citation sits in
        # ('In Miranda, 384 U.S. 436 (1966), the Court held that "..."'), is offered for this case too.
        bound = items[groups[number + 1][0]]['start_index'] if number + 1 < len(groups) else len(text)
        stop = text.find('\n\n', last['end_index'], bound)
        bound = stop if stop >= 0 else bound
        tail = text[last['end_index']:bound]
        after = TAIL.match(tail)
        offer(primary, quotes_in(after.group(1)))
        rest = tail[after.end():]
        consumed = after.end()
        if rest.lstrip()[:1] == ',' or rest.lstrip()[:1].islower():
            end_of_sentence = sentence_end(rest)
            offer(primary, quotes_in(rest[:end_of_sentence]))
            consumed += end_of_sentence
        floor = last['end_index'] + consumed
        last_primary = primary
    if last_primary is not None:
        shorts = list(SHORT_FORM.finditer(text, floor))
        if shorts:
            offer(last_primary, quotes_in(text[floor:shorts[-1].start()]))
    for report in reports:
        quotes = quoted.get(report.id, [])[:6]
        if not quotes or not report.case:
            continue
        if report.name_check.verdict == 'MISMATCH':
            # A quotation is checked only against the case the brief named: under the wrong name it means nothing.
            report.unchecked_quotes = quotes
        else:
            report.pending_quotes = quotes
    for report in reports:
        finish(report)
    if not defer_quotes:
        waiting = [report for report in reports if report.pending_quotes]
        if len(waiting) > MAX_OPINIONS:
            warnings.append(f'Quotations were checked for the first {MAX_OPINIONS} citations only.')
        for position, report in enumerate(waiting[:MAX_OPINIONS]):  # in order: CourtListener allows 5 requests a minute
            if time.monotonic() > deadline - REQUEST_SECONDS:
                warnings.append(f'Time ran out before {len(waiting[:MAX_OPINIONS]) - position} citations\' quotations were '
                                'checked. They are marked CHECKING: send each to POST /api/briefs/quotes.')
                break
            await check_quotes(report, courtlistener, deadline)
    return BriefReport(origin='live', checked_at=now(), text=text, citations=reports,
                       summary=summarize(reports), warnings=warnings)
