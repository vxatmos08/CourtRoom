import re
import unicodedata
from difflib import SequenceMatcher

from app.models import FetchResult, FetchStatus, QuoteResult


def normalize_with_positions(text: str) -> tuple[str, list[int]]:
    # Keep an offset map so the UI can highlight the passage in the original clean text.
    removed = set()
    for match in re.finditer(r'(?<=\w)[-\u2010\u00ad][ \t]*\r?\n\s*(?=\w)', text):
        removed.update(range(match.start(), match.end()))
    chars, positions = [], []
    translation = str.maketrans({'“': '"', '”': '"', '‘': "'", '’': "'", '–': '-', '—': '-'})
    for index, char in enumerate(text):
        if index in removed or char == '\u00ad':
            continue
        for normalized in unicodedata.normalize('NFKC', char).translate(translation).casefold():
            normalized = ' ' if normalized.isspace() else normalized
            if normalized == ' ' and (not chars or chars[-1] == ' '):
                continue
            chars.append(normalized)
            positions.append(index)
    if chars and chars[-1] == ' ':
        chars.pop()
        positions.pop()
    return ''.join(chars), positions


def verify_quote(quote: str, source: FetchResult) -> QuoteResult:
    if source.status != FetchStatus.OK or not source.text.strip():
        return QuoteResult(verdict='SOURCE UNREACHABLE', method='none',
                           explanation=f'No verifiable source text: {source.status}. {source.detail}')
    text, offsets = normalize_with_positions(source.text)
    needle, _ = normalize_with_positions(quote)
    start = text.find(needle) if needle else -1
    if start >= 0:
        begin, end = offsets[start], offsets[start + len(needle) - 1] + 1
        return QuoteResult(verdict='VERIFIED', method='normalized_exact', similarity=1,
                           matched_passage=source.text[begin:end], start=begin, end=end,
                           explanation='Exact match after whitespace, Unicode, quote, case and line-hyphen normalization.')
    # Lexical similarity is not semantic entailment. Require six words and high overlap.
    words = list(re.finditer(r'\S+', text))
    count = len(needle.split())
    best, span = 0.0, None
    if count >= 6:
        target_words = set(needle.split())
        for index in range(len(words)):
            for size in (max(3, count - 2), count, count + 2):
                if index + size > len(words):
                    continue
                a, b = words[index].start(), words[index + size - 1].end()
                candidate = text[a:b]
                overlap = len(target_words.intersection(candidate.split())) / max(1, len(target_words))
                if overlap < 0.65:
                    continue
                ratio = SequenceMatcher(None, needle, candidate, autojunk=False).ratio()
                if ratio > best:
                    best, span = ratio, (a, b)
    if best >= 0.84 and span:
        begin, end = offsets[span[0]], offsets[span[1] - 1] + 1
        return QuoteResult(verdict='PARAPHRASED', method='fuzzy_lexical', similarity=round(best, 4),
                           matched_passage=source.text[begin:end], start=begin, end=end,
                           explanation='Similar wording found in code, not an exact quotation. Lexical overlap does not prove equivalent meaning, including negation.')
    return QuoteResult(verdict='NOT FOUND', method='none', similarity=round(best, 4),
                       explanation='No exact or sufficiently close lexical match in fetched text.' +
                       (' Only a truncated portion was checked.' if source.truncated else ' This does not prove absence from inaccessible content.'))
