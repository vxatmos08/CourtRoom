from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_BRIEF_CHARS = 64_000  # CourtListener reads at most 64,000 characters per lookup.


def without_surrogates(value):
    # A lone UTF-16 surrogate is valid JSON but cannot be encoded back out: drop it from every string sent to us.
    if isinstance(value, str):
        return value.encode('utf-8', 'ignore').decode('utf-8') if any('\ud800' <= c <= '\udfff' for c in value) else value
    if isinstance(value, list):
        return [without_surrogates(item) for item in value]
    if isinstance(value, dict):
        return {key: without_surrogates(item) for key, item in value.items()}
    return value


class InputModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    @model_validator(mode='before')
    @classmethod
    def clean_text(cls, data):
        return without_surrogates(data)


class BriefRequest(InputModel):
    text: str = Field(min_length=10, max_length=MAX_BRIEF_CHARS,
                      description='Brief, memo or motion text, up to 64,000 characters (about 50 pages).')
    defer_quotes: bool = Field(default=False, description=(
        'Return as soon as citations are looked up, leaving quotations in pending_quotes for POST /api/briefs/quotes. '
        'CourtListener allows 5 opinion requests a minute, so checking every quotation in one call can be slow.'))


class UploadRequest(InputModel):
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=4, max_length=4_200_000,
                                description='The .pdf, .docx or .txt file, base64-encoded; up to 3 MB.')


class ExtractedText(BaseModel):
    filename: str
    text: str
    pages: int | None = None
    truncated: bool = False
    warnings: list[str] = Field(default_factory=list)


class FetchStatus(StrEnum):
    OK = 'OK'
    PAYWALLED = 'PAYWALLED'
    UNREACHABLE = 'UNREACHABLE'
    NON_TEXT = 'NON_TEXT'
    EMPTY = 'EMPTY'
    TOO_LARGE = 'TOO_LARGE'
    BLOCKED = 'BLOCKED'


class FetchResult(BaseModel):
    requested: str
    url: str
    status: FetchStatus
    text: str = ''
    title: str | None = None
    content_type: str | None = None
    http_status: int | None = None
    detail: str = ''
    truncated: bool = False


class QuoteResult(BaseModel):
    verdict: Literal['VERIFIED', 'PARAPHRASED', 'NOT FOUND', 'SOURCE UNREACHABLE']
    method: Literal['normalized_exact', 'fuzzy_lexical', 'none']
    similarity: float = 0
    matched_passage: str | None = None
    start: int | None = None
    end: int | None = None
    position_basis: str = 'Zero-based Python character offsets into the opinion text; end is exclusive.'
    explanation: str


LookupStatus = Literal['FOUND', 'AMBIGUOUS', 'NOT FOUND', 'UNKNOWN REPORTER', 'NOT CHECKED']
CitationVerdict = Literal['CHECKS OUT', 'PROBLEM', 'NOT FOUND', 'NEEDS REVIEW', 'CHECKING']


class CaseMatch(BaseModel):
    cluster_id: int
    case_name: str
    date_filed: str | None = None
    url: str
    citations: list[str] = Field(default_factory=list)
    opinion_ids: list[int] = Field(default_factory=list, max_length=4, description='Lead opinion first, then up to three others.')


class NameCheck(BaseModel):
    verdict: Literal['MATCH', 'MISMATCH', 'NO NAME', 'NOT CHECKED']
    cited_name: str | None = None
    explanation: str


class YearCheck(BaseModel):
    verdict: Literal['MATCH', 'MISMATCH', 'NO YEAR', 'NOT CHECKED']
    cited_year: int | None = None
    case_year: int | None = None


class QuoteCheck(BaseModel):
    quote: str
    result: QuoteResult


class CitationReport(BaseModel):
    id: str
    citation: str
    normalized: list[str] = Field(default_factory=list)
    start: int
    end: int
    proposition: str = Field(description='Brief text the citation is offered for, ending where the case name starts.')
    parallel_of: str | None = Field(default=None, description='Id of the citation this one is a parallel cite of.')
    lookup: LookupStatus
    lookup_detail: str = ''
    matches: list[CaseMatch] = Field(default_factory=list)
    case: CaseMatch | None = Field(default=None, description='The match the checks ran against.')
    name_check: NameCheck
    year_check: YearCheck
    quotes: list[QuoteCheck] = Field(default_factory=list)
    pending_quotes: list[Annotated[str, Field(max_length=1500)]] = Field(default_factory=list, max_length=6)
    unchecked_quotes: list[str] = Field(default_factory=list, max_length=6,
                                        description='Quotations not checked because the citation is for a different case.')
    seal: str = Field(default='', max_length=64, description='Server signature. Send the citation back unchanged.')
    opinion_detail: str = ''
    verdict: CitationVerdict
    reasons: list[str] = Field(default_factory=list)


class BriefSummary(BaseModel):
    total: int = 0
    checks_out: int = 0
    problem: int = 0
    not_found: int = 0
    needs_review: int = 0
    checking: int = 0


class BriefReport(BaseModel):
    origin: Literal['live', 'sample']
    checked_at: str
    text: str
    citations: list[CitationReport]
    summary: BriefSummary
    warnings: list[str] = Field(default_factory=list)
    note: str | None = None


class QuotesRequest(InputModel):
    citation: CitationReport


class ArgueRequest(InputModel):
    proposition: str = Field(min_length=12, max_length=4000)
    citation: str = Field(min_length=3, max_length=300)
    cluster_id: int = Field(ge=1)
    quote_verdicts: list[Literal['VERIFIED', 'PARAPHRASED', 'NOT FOUND', 'SOURCE UNREACHABLE']] = Field(
        default_factory=list, max_length=12)


class ArgueInput(InputModel):
    citation: CitationReport = Field(description='One citation exactly as /check or /quotes returned it.')


class Argument(InputModel):
    argument: str = Field(min_length=12, max_length=2400)
    evidence_quotes: list[str] = Field(default_factory=list, max_length=3)


Verdict = Literal['SUPPORTED', 'PARTIALLY SUPPORTED', 'UNSUPPORTED', 'MISCITED']


class JudgeDecision(InputModel):
    verdict: Verdict
    confidence: float = Field(ge=0, le=1)
    ruling: str = Field(min_length=12, max_length=2400)
    evidence_quotes: list[str] = Field(default_factory=list, max_length=3)


class RoleResult(BaseModel):
    role: Literal['Prosecutor', 'Defender', 'Judge']
    mode: Literal['live', 'mock', 'error']
    attempts: int = 0
    content: Argument | JudgeDecision | None = None
    error: str | None = None


class Ruling(BaseModel):
    verdict: Verdict
    confidence: float = Field(ge=0, le=1)
    ruling: str
    basis: Literal['model', 'code_guard', 'unavailable']
    proposed_verdict: Verdict | None = None
    guardrails: list[str] = Field(default_factory=list)


class ArgueResult(BaseModel):
    cluster_id: int
    case_name: str
    context_note: str
    prosecutor: RoleResult
    defender: RoleResult
    judge: RoleResult
    ruling: Ruling
