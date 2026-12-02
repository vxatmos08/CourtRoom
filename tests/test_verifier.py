import pytest

from app.models import FetchResult, FetchStatus
from app.verifier import verify_quote


def document(text, **kwargs):
    return FetchResult(requested='https://example.edu/paper', url='https://example.edu/paper',
                       status=FetchStatus.OK, text=text, **kwargs)


@pytest.mark.parametrize(('text', 'quote'), [
    ('The treatment improved outcomes.', 'The treatment improved outcomes.'),
    ('THE treatment\n   improved outcomes.', 'the treatment improved outcomes.'),
    ('The “treatment” improved outcomes.', 'the "treatment" improved outcomes.'),
    ('The inter-\nvention improved outcomes.', 'The intervention improved outcomes.'),
    ('The inter\u00advention improved outcomes.', 'The intervention improved outcomes.'),
])
def test_exact_normalization_and_offsets(text, quote):
    result = verify_quote(quote, document('Preface. ' + text + ' Epilogue.'))
    assert result.verdict == 'VERIFIED'
    assert result.method == 'normalized_exact'
    assert result.matched_passage == ('Preface. ' + text + ' Epilogue.')[result.start:result.end]


def test_fuzzy_is_not_an_exact_quote():
    result = verify_quote('The study found a significant improvement in patient outcomes.',
                          document('The study found a substantial improvement in patient outcomes.'))
    assert result.verdict == 'PARAPHRASED'
    assert result.method == 'fuzzy_lexical'
    assert result.similarity < 1


def test_invented_quote_is_not_found():
    result = verify_quote('Unicorns cured all diseases in a single day.',
                          document('The trial evaluated treatment safety in adult volunteers.'))
    assert result.verdict == 'NOT FOUND'
    assert result.matched_passage is None


def test_negation_may_be_fuzzy_but_never_verified():
    result = verify_quote('The treatment did improve patient outcomes in the study.',
                          document('The treatment did not improve patient outcomes in the study.'))
    assert result.verdict != 'VERIFIED'
    assert result.verdict in ('PARAPHRASED', 'NOT FOUND')
    assert 'equivalent meaning' in result.explanation or result.verdict == 'NOT FOUND'


@pytest.mark.parametrize('status', [value for value in FetchStatus if value != FetchStatus.OK])
def test_unavailable_source_never_becomes_not_found(status):
    result = verify_quote('The treatment improved outcomes.', FetchResult(
        requested='https://example.edu', url='https://example.edu', status=status))
    assert result.verdict == 'SOURCE UNREACHABLE'


def test_truncated_text_caveat():
    result = verify_quote('This quotation was invented entirely.', document('Different text.', truncated=True))
    assert result.verdict == 'NOT FOUND'
    assert 'truncated' in result.explanation
