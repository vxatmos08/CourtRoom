import base64
import io
import zipfile

import httpx
import pytest

from app.brief import check_brief, check_quote, check_quotes, cited_name, cited_year, quotes_in
from app.courtlistener import CourtListener, CourtListenerError, markup_to_text
from app.debate import constrain, relevant_context, validate_evidence
from app.documents import DocumentError, extract
from app.models import (ArgueRequest, Argument, FetchResult, FetchStatus, JudgeDecision, RoleResult, UploadRequest)

OPINION = ('Recovery for a personal injury suffered on board an aircraft, if not allowed under the Convention, '
           'is not available at all. The Convention addresses the carrier\'s liability for passenger injuries.')


def cluster(cluster_id, name, date='1999-01-12', **extra):
    return {'id': cluster_id, 'case_name': name, 'date_filed': date, 'absolute_url': f'/opinion/{cluster_id}/x/',
            'sub_opinions': [f'https://www.courtlistener.com/api/rest/v4/opinions/{cluster_id}0/'], **extra}


class FakeCourtListener(CourtListener):
    def __init__(self, items, texts=None):
        super().__init__(httpx.AsyncClient(), 'test-token')
        self.items, self.texts, self.fetched, self.throttled = items, texts or {}, [], False

    async def lookup(self, text, deadline=None):
        return self.items

    async def opinion(self, opinion, deadline=None):
        if self.throttled:
            raise CourtListenerError('CourtListener rate limit reached; try again in a minute.', 429)
        self.fetched.append(opinion // 10)
        return self.texts.get(opinion // 10, '')


def item(text, citation, status=200, clusters=(), normalized=None):
    start = text.index(citation)
    return {'citation': citation, 'normalized_citations': normalized or [citation], 'start_index': start,
            'end_index': start + len(citation), 'status': status, 'error_message': '', 'clusters': list(clusters)}


@pytest.mark.parametrize(('text', 'expected'), [
    ('See Zicherman v. Korean Air Lines Co., ', 'Zicherman v. Korean Air Lines Co.'),
    ('The court in El Al Israel Airlines, Ltd. v. Tsui Yuan Tseng, ', 'El Al Israel Airlines, Ltd. v. Tsui Yuan Tseng'),
    ('Claims fail. Varghese v. China Southern Airlines Co., Ltd., ', 'Varghese v. China Southern Airlines Co., Ltd.'),
    ('as held in Estate of Durden v. KLM Royal Dutch Airlines, ', 'Estate of Durden v. KLM Royal Dutch Airlines'),
    ('See In re Air Crash Near Clarence Center, ', 'In re Air Crash Near Clarence Center'),
    ('no case name before this ', None),
    ('174 F.3d 366 (2d Cir. 1999). Martinez v. Delta Air Lines, Inc., ', 'Martinez v. Delta Air Lines, Inc.'),
    ('The conduct violates Section 2. United States v. Microsoft Corp., ', 'United States v. Microsoft Corp.'),
    ('That is barred by the Act. People v. Smith, ', 'People v. Smith'),
])
def test_cited_name_reads_the_case_name_before_the_citation(text, expected):
    assert cited_name(text, 0, len(text)) == expected


def test_year_skips_pin_cites_and_court_names():
    text = '925 F.3d 1339, 1345 (11th Cir. 2019).'
    assert cited_year(text, len('925 F.3d 1339')) == 2019
    assert cited_year('1 U.S. 1 and more', len('1 U.S. 1')) is None


def test_quotes_need_four_words_and_ellipses_split_the_check():
    assert quotes_in('the “on board” test and "is not available at all" here') == ['is not available at all']
    opinion = FetchResult(requested='x', url='x', status=FetchStatus.OK, text=OPINION)
    assert check_quote('[r]ecovery for a personal injury . . . is not available at all', opinion).verdict == 'VERIFIED'
    assert check_quote('recovery for a personal injury … is always available to passengers', opinion).verdict == 'NOT FOUND'


async def test_brief_flags_wrong_case_wrong_year_misquote_and_missing_case():
    text = ('Recovery outside the treaty "is not available at all." El Al Israel Airlines, Ltd. v. Tsui Yuan Tseng, '
            '525 U.S. 155, 161 (1999).\n\nThe carrier is liable. Varghese v. China Southern Airlines Co., 925 F.3d 1339 '
            '(11th Cir. 2019).\n\nCourts agree that "the Convention never limits passenger claims in any way." '
            'Zicherman v. Korean Air Lines Co., 516 U.S. 217 (1997).\n\nSee Miller v. United Airlines, Inc., 174 F.3d 366 (2d Cir. 1999).')
    fake = FakeCourtListener([
        item(text, '525 U.S. 155', clusters=[cluster(1, 'El Al Israel Airlines, Ltd. v. Tsui Yuan Tseng')]),
        item(text, '925 F.3d 1339', clusters=[cluster(2, 'Jones v. Smith Trucking', '2019-05-01')]),
        item(text, '516 U.S. 217', clusters=[cluster(3, 'Zicherman v. Korean Air Lines Co.', '1996-01-16')]),
        item(text, '174 F.3d 366', status=404),
    ], texts={1: OPINION, 3: OPINION})
    report = await check_brief(text, fake)
    tseng, varghese, zicherman, miller = report.citations
    assert tseng.verdict == 'CHECKS OUT' and tseng.quotes[0].result.verdict == 'VERIFIED'
    assert varghese.verdict == 'PROBLEM' and varghese.name_check.verdict == 'MISMATCH'
    assert zicherman.verdict == 'PROBLEM'
    assert zicherman.year_check.verdict == 'MISMATCH' and zicherman.quotes[0].result.verdict == 'NOT FOUND'
    assert miller.verdict == 'NOT FOUND' and 'Westlaw or Lexis' in miller.reasons[0]
    assert report.summary.model_dump() == {'total': 4, 'checks_out': 1, 'problem': 2, 'not_found': 1, 'needs_review': 0, 'checking': 0}
    assert fake.fetched == [1, 3]


async def test_parallel_cites_share_the_name_and_westlaw_numbers_are_not_called_fake():
    text = ('Zicherman v. Korean Air Lines Co., 516 U.S. 217, 116 S. Ct. 629 (1996). '
            'Martinez v. Delta Air Lines, Inc., 2019 WL 4639462 (Tex. App. 2019).')
    zicherman = cluster(3, 'Zicherman v. Korean Air Lines Co.', '1996-01-16')
    fake = FakeCourtListener([item(text, '516 U.S. 217', clusters=[zicherman]),
                              item(text, '116 S. Ct. 629', clusters=[zicherman]),
                              item(text, '2019 WL 4639462', status=404)])
    report = await check_brief(text, fake)
    first, parallel, westlaw = report.citations
    assert first.year_check.verdict == 'MATCH' and first.verdict == 'CHECKS OUT'
    assert parallel.parallel_of == first.id
    assert westlaw.verdict == 'NEEDS REVIEW' and 'proprietary' in westlaw.reasons[0]
    assert report.summary.total == 2


async def test_ambiguous_citation_resolves_by_name_or_asks_for_review():
    text = 'Smith v. Jones, 1 H. 150 (1850). Brown v. Green, 1 H. 151 (1850).'
    options = [cluster(4, 'Smith v. Jones', '1850-01-01'), cluster(5, 'Other v. Party', '1850-01-01')]
    report = await check_brief(text, FakeCourtListener([item(text, '1 H. 150', 300, options),
                                                        item(text, '1 H. 151', 300, options)]))
    assert report.citations[0].case.cluster_id == 4 and report.citations[0].verdict == 'CHECKS OUT'
    assert report.citations[1].case is None and report.citations[1].verdict == 'NEEDS REVIEW'


async def test_no_citations_is_a_warning_not_an_error():
    report = await check_brief('No cases here at all.', FakeCourtListener([]))
    assert report.citations == [] and 'No case citations' in report.warnings[0]


async def test_courtlistener_requires_a_token_and_never_echoes_it():
    async with httpx.AsyncClient() as client:
        with pytest.raises(CourtListenerError) as missing:
            await CourtListener(client, '').lookup('1 U.S. 1')
    assert missing.value.status == 503
    seen = []

    def handler(request):
        seen.append(request.headers['authorization'])
        return httpx.Response(401, json={'detail': 'Invalid token.'})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CourtListenerError) as rejected:
            await CourtListener(client, 'secret-token').lookup('1 U.S. 1')
    assert seen == ['Token secret-token'] and 'secret-token' not in str(rejected.value)


async def test_opinion_text_prefers_marked_up_text_and_caches():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json={'id': 10, 'html_with_citations': '<p>First   part.</p><p>Second part.</p>',
                                         'plain_text': 'ignored'})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        courtlistener = CourtListener(client, 'token')
        first = await courtlistener.opinion_text(cluster(1, 'A v. B'))
        second = await courtlistener.opinion_text(cluster(1, 'A v. B'))
    assert first.text == second.text == 'First part.\nSecond part.' and len(calls) == 1
    assert markup_to_text('<p>a</p>\n\n\n<p>b</p>') == 'a\n\nb'


def encoded(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_docx_text_includes_footnotes():
    namespace = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('word/document.xml', f'<w:document {namespace}><w:body><w:p><w:r><w:t>Body cites </w:t></w:r>'
                                              '<w:r><w:t>1 U.S. 1.</w:t></w:r></w:p></w:body></w:document>')
        archive.writestr('word/footnotes.xml', f'<w:footnotes {namespace}><w:footnote><w:p><w:r><w:t>See 2 U.S. 2.</w:t>'
                                               '</w:r></w:p></w:footnote></w:footnotes>')
    result = extract(UploadRequest(filename='brief.docx', content_base64=encoded(buffer.getvalue())))
    assert result.text == 'Body cites 1 U.S. 1.\n\nFootnotes\n\nSee 2 U.S. 2.'


@pytest.mark.parametrize(('name', 'data', 'message'), [
    ('brief.doc', b'old', '.docx'),
    ('brief.pdf', b'not a pdf', 'not a PDF'),
    ('brief.docx', b'not a zip', 'damaged'),
    ('brief.txt', b'   ', 'No text'),
])
def test_bad_uploads_explain_themselves(name, data, message):
    with pytest.raises(DocumentError, match=message):
        extract(UploadRequest(filename=name, content_base64=encoded(data)))


def test_long_text_is_cut_to_the_lookup_limit():
    result = extract(UploadRequest(filename='brief.txt', content_base64=encoded(b'a' * 70_000)))
    assert result.truncated and len(result.text) == 64_000


def test_review_keeps_code_in_charge():
    request = ArgueRequest(proposition='The treaty bars local claims entirely.', citation='525 U.S. 155', cluster_id=1,
                           quote_verdicts=['NOT FOUND'])
    judge = RoleResult(role='Judge', mode='live', content=JudgeDecision(verdict='SUPPORTED', confidence=0.9,
                                                                       ruling='The opinion supports this proposition.'))
    assert constrain(request, judge, False, False).verdict == 'MISCITED'
    request.quote_verdicts = ['PARAPHRASED']
    capped = constrain(request, judge, True, False)
    assert capped.verdict == 'PARTIALLY SUPPORTED' and capped.confidence == 0.6
    assert constrain(request, judge, False, True).basis == 'unavailable'


def test_invented_passages_are_withheld_and_long_opinions_are_excerpted():
    made_up = RoleResult(role='Defender', mode='live', content=Argument(
        argument='The court said "carriers are always liable for everything" plainly.'))
    assert validate_evidence(made_up, OPINION).mode == 'error'
    opinion = ('filler text about nothing in particular. ' * 400) + 'The Convention preempts local passenger claims.'
    context, partial = relevant_context(opinion, 'The Convention preempts passenger claims.')
    assert partial and 'preempts local passenger claims' in context and len(context) < len(opinion)


async def test_string_cites_share_the_sentence_but_not_its_quotes():
    text = ('Courts reject tolling, holding it "is never available to any passenger." Alpha v. Beta, 1 F.3d 1 '
            '(2d Cir. 1999); Gamma v. Delta, 2 F.3d 2 (2d Cir. 1999).')
    fake = FakeCourtListener([item(text, '1 F.3d 1', clusters=[cluster(1, 'Alpha v. Beta')]),
                              item(text, '2 F.3d 2', clusters=[cluster(2, 'Gamma v. Delta')])],
                             texts={1: OPINION, 2: OPINION})
    first, second = (await check_brief(text, fake)).citations
    assert second.proposition == first.proposition and second.name_check.verdict == 'MATCH'
    assert len(first.quotes) == 1 and second.quotes == []


async def test_short_rate_limits_are_waited_out_and_long_ones_reported():
    from datetime import datetime, timedelta, timezone
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            soon = (datetime.now(timezone.utc) + timedelta(seconds=0.1)).isoformat()
            return httpx.Response(429, json={'wait_until': soon})
        return httpx.Response(200, json=[])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await CourtListener(client, 'token').lookup('1 U.S. 1') == [] and len(calls) == 2

    def slow(request):
        later = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
        return httpx.Response(429, json={'wait_until': later})
    async with httpx.AsyncClient(transport=httpx.MockTransport(slow)) as client:
        with pytest.raises(CourtListenerError) as limited:
            await CourtListener(client, 'token').lookup('1 U.S. 1')
    assert limited.value.status == 429


async def test_deferred_quotes_wait_and_a_throttled_opinion_is_never_called_missing():
    text = 'The rule is that "if not allowed under the Convention, is not available at all." Alpha v. Beta, 1 U.S. 1 (1999).'
    fake = FakeCourtListener([item(text, '1 U.S. 1', clusters=[cluster(1, 'Alpha v. Beta')])], texts={1: OPINION})
    report = await check_brief(text, fake, defer_quotes=True)
    citation = report.citations[0]
    assert citation.verdict == 'CHECKING' and citation.pending_quotes and fake.fetched == []
    assert report.summary.checking == 1
    fake.throttled = True
    limited = await check_quotes(citation.model_copy(deep=True), fake)
    assert limited.verdict == 'NEEDS REVIEW' and limited.quotes[0].result.verdict == 'SOURCE UNREACHABLE'
    fake.throttled = False
    checked = await check_quotes(citation, fake)
    assert checked.verdict == 'CHECKS OUT' and checked.quotes[0].result.verdict == 'VERIFIED'
    assert checked.pending_quotes == [] and checked.opinion_detail == 'Checked the lead opinion.'


async def test_other_opinions_are_read_only_when_the_lead_lacks_the_quote():
    text = 'A judge wrote "the Convention addresses the carrier\'s liability for passenger injuries." Alpha v. Beta, 1 U.S. 1 (1999).'
    case = cluster(1, 'Alpha v. Beta')
    case['sub_opinions'] = ['https://www.courtlistener.com/api/rest/v4/opinions/10/',
                            'https://www.courtlistener.com/api/rest/v4/opinions/20/']
    fake = FakeCourtListener([item(text, '1 U.S. 1', clusters=[case])], texts={1: 'Lead opinion text only.', 2: OPINION})
    citation = (await check_brief(text, fake)).citations[0]
    assert fake.fetched == [1, 2] and citation.verdict == 'CHECKS OUT'
    assert citation.opinion_detail.startswith('Checked 2 opinions')


async def test_pin_cites_and_parentheticals_do_not_leak_into_the_next_sentence():
    text = ('Recovery "is not available at all." Alpha v. Beta, 1 U.S. 1, 161 (1999). An accident is unusual. '
            'Gamma v. Delta, 2 U.S. 2 (1985).')
    fake = FakeCourtListener([item(text, '1 U.S. 1', clusters=[cluster(1, 'Alpha v. Beta')]),
                              item(text, '2 U.S. 2', clusters=[cluster(2, 'Gamma v. Delta', '1985-01-01')])])
    second = (await check_brief(text, fake, defer_quotes=True)).citations[1]
    assert second.proposition == 'An accident is unusual.'


MARBURY = ('It is emphatically the province and duty of the judicial department to say what the law is. '
           'Those who apply the rule to particular cases, must of necessity expound and interpret that rule.')


def opinion(text):
    return FetchResult(requested='x', url='x', status=FetchStatus.OK, text=text)


@pytest.mark.parametrize('quote', [
    'It is emphatically the province and duty of the [courts] to say what the law [is].',  # words replaced
    '[i]t is emphatically the province and duty of the judicial department to say what the law is.',  # case changed
    'those who apply the rule to particular cases, must of necessity expound and interpret that rule,',  # end comma
    'It is emphatically the province . . . of the judicial department to say what the law is',
])
def test_ordinary_quotation_edits_are_verified(quote):
    assert check_quote(quote, opinion(MARBURY)).verdict == 'VERIFIED'


def test_nested_single_quotes_match_the_opinions_double_quotes():
    text = 'The doctrine of “separate but equal” has no place in the field of public education.'
    assert check_quote("The doctrine of ‘separate but equal’ has no place in the field of public education.",
                       opinion(text)).verdict == 'VERIFIED'


def test_fuzzy_matching_stays_fast_on_common_words():
    import time
    filler = ' '.join(['the of and to a in that is was he for it with as his on be at by'] * 1800)
    quote = ' '.join(['the of and to a in that is was he'] * 10)
    started = time.monotonic()
    check_quote(quote, opinion(filler + ' ' + MARBURY))
    assert time.monotonic() - started < 5


async def test_duplicate_records_of_one_case_are_not_ambiguous():
    text = 'Counsel is required. Gideon v. Wainwright, 372 U.S. 335 (1964).'
    records = [cluster(1, 'Gideon v. Wainwright', '1963-03-18'), cluster(2, 'Gideon v. Wainwright', '1963-03-18')]
    citation = (await check_brief(text, FakeCourtListener([item(text, '372 U.S. 335', 300, records)]), True)).citations[0]
    assert citation.case is not None and citation.verdict == 'PROBLEM'  # the wrong year is no longer hidden
    assert citation.year_check.verdict == 'MISMATCH'


async def test_different_cases_sharing_a_citation_stay_ambiguous():
    text = 'A point. Alpha v. Beta, 1 U.S. 1 (1999).'
    records = [cluster(1, 'Gamma v. Delta'), cluster(2, 'Epsilon v. Zeta')]
    citation = (await check_brief(text, FakeCourtListener([item(text, '1 U.S. 1', 300, records)]), True)).citations[0]
    assert citation.case is None and citation.verdict == 'NEEDS REVIEW' and 'Gamma v. Delta' in citation.reasons[0]


async def test_a_quotation_after_the_citation_in_the_same_sentence_is_checked():
    text = ('In Alpha v. Beta, 1 U.S. 1 (1999), the Court held that "recovery is never available for any injury at all." '
            'Gamma v. Delta, 2 U.S. 2 (1999), is different.')
    fake = FakeCourtListener([item(text, '1 U.S. 1', clusters=[cluster(1, 'Alpha v. Beta')]),
                              item(text, '2 U.S. 2', clusters=[cluster(2, 'Gamma v. Delta')])], texts={1: OPINION})
    first, second = (await check_brief(text, fake)).citations
    assert first.verdict == 'PROBLEM' and first.quotes[0].result.verdict == 'NOT FOUND'
    assert second.quotes == [] and second.pending_quotes == []


async def test_quotes_in_parentheticals_and_before_id_go_to_the_right_case():
    text = ('Alpha v. Beta, 1 U.S. 1, 5 (1999) ("if not allowed under the Convention, is not available at all"). '
            'And "the Convention addresses the carrier\'s liability for passenger injuries." Id. at 6. '
            'Gamma v. Delta, 2 U.S. 2 (1999).')
    fake = FakeCourtListener([item(text, '1 U.S. 1', clusters=[cluster(1, 'Alpha v. Beta')]),
                              item(text, '2 U.S. 2', clusters=[cluster(2, 'Gamma v. Delta')])], texts={1: OPINION})
    report = await check_brief(text, fake, True)
    first, second = report.citations
    assert len(first.pending_quotes) == 2 and second.pending_quotes == []
    assert any('short-form' in warning for warning in report.warnings)


async def test_quotes_under_a_wrong_case_name_are_listed_as_unchecked():
    text = 'The rule is that "recovery is never available for any injury at all." Alpha v. Beta, 1 U.S. 1 (1999).'
    fake = FakeCourtListener([item(text, '1 U.S. 1', clusters=[cluster(1, 'Omega v. Sigma')])])
    citation = (await check_brief(text, fake, True)).citations[0]
    assert citation.verdict == 'PROBLEM' and citation.unchecked_quotes and not citation.pending_quotes


def test_long_gaps_between_citations_do_not_freeze_the_parser():
    import time
    from app.brief import groups_of
    text = 'See 1 U.S. 1' + ' ' * 63_900 + 'x 2 U.S. 2'
    started = time.monotonic()
    groups_of([item(text, '1 U.S. 1'), item(text, '2 U.S. 2')], text)
    assert time.monotonic() - started < 0.5


@pytest.mark.parametrize('payload', [
    b'PK\x03\x04' + b'\x00' * 60,  # a zip header with nothing behind it
])
def test_damaged_word_files_are_a_clear_error(payload):
    with pytest.raises(DocumentError):
        extract(UploadRequest(filename='brief.docx', content_base64=base64.b64encode(payload).decode()))


def test_a_corrupted_word_entry_is_a_clear_error_not_a_crash():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('word/document.xml', '<w:document xmlns:w="x"><w:body/></w:document>' * 50)
    data = bytearray(buffer.getvalue())
    data[60] ^= 0xFF  # damage the compressed body so its checksum fails
    with pytest.raises(DocumentError):
        extract(UploadRequest(filename='brief.docx', content_base64=base64.b64encode(bytes(data)).decode()))


def test_model_quotes_in_any_quotation_style_must_come_from_the_opinion():
    context = 'The Convention addresses the carrier liability for passenger injuries.'
    for prose in ('The court said ‘recovery is always available to every passenger’.',
                  'The court said «recovery is always available to every passenger».'):
        result = RoleResult(role='Prosecutor', mode='live', attempts=1, content=Argument(argument=prose))
        assert validate_evidence(result, context).error
