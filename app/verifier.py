import heapq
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
    # Every quotation mark becomes one mark: a brief's nested 'single' quotes are the opinion's "double" ones.
    translation = str.maketrans({'“': '"', '”': '"', '‘': '"', '’': '"', "'": '"', '«': '"', '»': '"', '–': '-', '—': '-'})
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
    # A brief puts the sentence's period or comma inside the closing quote mark; the opinion may not.
    needle = needle.strip(' .,;:!?"')
    start = text.find(needle) if needle else -1
    if start >= 0:
        begin, end = offsets[start], offsets[start + len(needle) - 1] + 1
        return QuoteResult(verdict='VERIFIED', method='normalized_exact', similarity=1,
                           matched_passage=source.text[begin:end], start=begin, end=end,
                           explanation='Exact match after whitespace, Unicode, quote, case and line-hyphen normalization.')
    best, span = closest(needle, text)
    if best >= 0.84 and span:
        begin, end = offsets[span[0]], offsets[span[1] - 1] + 1
        return QuoteResult(verdict='PARAPHRASED', method='fuzzy_lexical', similarity=round(best, 4),
                           matched_passage=source.text[begin:end], start=begin, end=end,
                           explanation='Similar wording found in code, not an exact quotation. Lexical overlap does not prove equivalent meaning, including negation.')
    return QuoteResult(verdict='NOT FOUND', method='none', similarity=round(best, 4),
                       explanation='No exact or sufficiently close lexical match in fetched text.' +
                       (' Only a truncated portion was checked.' if source.truncated else ' This does not prove absence from inaccessible content.'))


MAX_FUZZY_WINDOWS = 150


def closest(needle: str, text: str) -> tuple[float, tuple[int, int] | None]:
    """The most similar passage to a quotation. Lexical similarity is not semantic entailment, so this needs six
    words and high word overlap, and compares only the best-overlapping windows so its cost stays bounded."""
    target = set(needle.split())
    count = len(needle.split())
    if count < 6 or not target:
        return 0.0, None
    words = list(re.finditer(r'\S+', text))
    tokens = [word.group() for word in words]
    windows = []
    for size in sorted({max(3, count - 2), count, count + 2}):
        seen: dict[str, int] = {}
        distinct = 0
        for index, token in enumerate(tokens):  # a sliding count of the quotation's words in each window
            if token in target:
                seen[token] = seen.get(token, 0) + 1
                distinct += seen[token] == 1
            if index >= size:
                old = tokens[index - size]
                if old in target:
                    seen[old] -= 1
                    distinct -= seen[old] == 0
            if index >= size - 1 and distinct >= 0.65 * len(target):
                windows.append((distinct, index - size + 1, size))
    best, span = 0.0, None
    matcher = SequenceMatcher(None, autojunk=False)
    matcher.set_seq2(needle)
    for _, first, size in heapq.nlargest(MAX_FUZZY_WINDOWS, windows):
        a, b = words[first].start(), words[first + size - 1].end()
        matcher.set_seq1(text[a:b])
        if matcher.real_quick_ratio() <= best or matcher.quick_ratio() <= best:
            continue
        ratio = matcher.ratio()
        if ratio > best:
            best, span = ratio, (a, b)
    return best, span
