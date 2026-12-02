"""Explicit sample data. Source excerpt is attributed; all AI-answer text is synthetic."""
from app.models import Claim, FetchResult, FetchStatus, Source

REAL_URL = 'https://journals.plos.org/plosmedicine/article?id=10.1371/journal.pmed.0020124'
FAKE_URL = 'https://doi.org/10.0000/courtroom-deliberately-fabricated-demo'
# 17-word excerpt, checked against the publisher page on 2 December 2026.
EXCERPT = 'The probability that a research claim is true may depend on study power and bias'
ATTRIBUTION = ('John P. A. Ioannidis (2005), Why Most Published Research Findings Are False, '
               'PLOS Medicine 2(8): e124. DOI: 10.1371/journal.pmed.0020124. CC BY. '
               'Short excerpt only; a correction is linked by the publisher (2022). '
               'This bundled snapshot is not a fresh full-paper fetch.')


def demo_claims() -> list[Claim]:
    return [
        Claim(id='power-and-bias', claim='Ioannidis argues that study power and bias affect the probability a research claim is true.',
              citation=REAL_URL, quote=EXCERPT),
        Claim(id='invented-quote', claim='Ioannidis says publication guarantees every research result is correct.',
              citation=REAL_URL, quote='Every published research finding is guaranteed to be correct.'),
        Claim(id='overclaim', claim='This sentence proves that every scientific result is false in every field.',
              citation=REAL_URL, quote=EXCERPT),
        Claim(id='fabricated-citation', claim='A new paper proves citation checks eliminate all research errors.',
              citation=FAKE_URL, quote='Citation verification eliminates all scientific error with absolute certainty.'),
    ]


def sample_evidence(claim: Claim) -> tuple[Source, FetchResult]:
    if claim.citation == REAL_URL:
        source = Source(id=REAL_URL, title='Why Most Published Research Findings Are False', url=REAL_URL,
                        provider='web', doi='https://doi.org/10.1371/journal.pmed.0020124',
                        publisher='PLOS', venue='PLOS Medicine', year=2005, work_type='essay')
        fetched = FetchResult(requested=REAL_URL, url=REAL_URL, status=FetchStatus.OK, text=EXCERPT,
                              title=source.title, content_type='text/plain', truncated=True,
                              detail='SAMPLE SNAPSHOT: ' + ATTRIBUTION)
    else:
        source = Source(id=FAKE_URL, title='Deliberately fabricated citation (sample data)', url=FAKE_URL, provider='web')
        fetched = FetchResult(requested=FAKE_URL, url=FAKE_URL, status=FetchStatus.UNREACHABLE,
                              detail='SAMPLE FIXTURE: deliberately fabricated citation. No live network lookup was performed.')
    return source, fetched


def demo_definition() -> dict:
    claims = demo_claims()
    return {'title': 'Can we trust a published claim?', 'sample_data': True,
            'label': 'Sample AI answer with real and invented citations; bundled excerpt, not live research.',
            'attribution': ATTRIBUTION,
            'answer': '\n\n'.join(f'{index}. {claim.claim} "{claim.quote}" [{index}]({claim.citation})'
                                    for index, claim in enumerate(claims, 1)),
            'claims': [claim.model_dump() for claim in claims]}
