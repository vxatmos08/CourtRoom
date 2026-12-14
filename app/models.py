from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class InputModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class SearchRequest(InputModel):
    query: str = Field(min_length=3, max_length=30_000, description='Research question or brief, up to 2,000 words.')
    limit: int = Field(default=6, ge=1, le=15)

    @field_validator('query')
    @classmethod
    def limit_query_words(cls, value: str) -> str:
        if len(value.split()) > 2_000:
            raise ValueError('Research questions can contain up to 2,000 words.')
        return value


class FetchRequest(InputModel):
    url_or_doi: str = Field(min_length=4, max_length=2048)


class VerifyRequest(FetchRequest):
    quote: str = Field(min_length=12, max_length=2000)

    @field_validator('quote')
    @classmethod
    def enough_words(cls, value: str) -> str:
        if len(value.split()) < 3:
            raise ValueError('Quote must contain at least three words.')
        return value


class Source(InputModel):
    id: str = Field(min_length=1, max_length=2048)
    title: str = Field(min_length=1, max_length=2000)
    url: HttpUrl
    provider: Literal['openalex', 'crossref', 'tavily', 'exa', 'web']
    doi: str | None = Field(default=None, max_length=500)
    publisher: str | None = Field(default=None, max_length=1000)
    venue: str | None = Field(default=None, max_length=1000)
    year: int | None = Field(default=None, ge=1500, le=2200)
    citation_count: int | None = Field(default=None, ge=0)
    work_type: str | None = Field(default=None, max_length=100)
    peer_reviewed: bool | None = None
    retracted: bool | None = None
    snippet: str = Field(default='', max_length=5000)
    highlights: list[str] = Field(default_factory=list, max_length=5,
                                  description='Passages the search provider matched; check them in code before trusting them.')


class Credibility(BaseModel):
    domain: str
    domain_type: str
    publisher: str | None
    venue: str | None
    peer_reviewed: bool | None
    citation_count: int | None
    publication_year: int | None
    retraction_flag: bool | None
    score: int = Field(ge=0, le=100)
    reasons: list[str]
    caveat: str = 'Metadata heuristic, not a truth score. Unknown is not false; citation counts do not prove a claim.'


class RankedSource(BaseModel):
    source: Source
    credibility: Credibility


class SearchResponse(BaseModel):
    query: str
    mode: Literal['live'] = 'live'
    sources: list[RankedSource]
    provider_status: dict[str, str]
    warnings: list[str]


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
    position_basis: str = 'Zero-based Python character offsets into fetched clean text; end is exclusive.'
    explanation: str


class VerifyResponse(BaseModel):
    source: FetchResult
    quote_check: QuoteResult


class Claim(InputModel):
    id: str = Field(min_length=1, max_length=80)
    claim: str = Field(min_length=12, max_length=1500)
    citation: str = Field(min_length=4, max_length=2048)
    quote: str = Field(min_length=12, max_length=2000)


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
    basis: Literal['model', 'mock', 'code_guard', 'unavailable']
    proposed_verdict: Verdict | None = None
    guardrails: list[str] = Field(default_factory=list)


class TrialResult(BaseModel):
    claim: Claim
    source: Source
    fetched: FetchResult
    credibility: Credibility
    quote_check: QuoteResult
    evidence_origin: Literal['sample_snapshot', 'live_fetch']
    context_truncated: bool = False
    prosecutor: RoleResult
    defender: RoleResult
    judge: RoleResult
    ruling: Ruling
    trace: list[str]


class CaseSummary(BaseModel):
    total: int = 0
    completed: int = 0
    verified: int = 0
    paraphrased: int = 0
    not_found: int = 0
    source_unreachable: int = 0
    failed: int = 0
    verdicts: dict[str, int] = Field(default_factory=dict)


class CaseFile(BaseModel):
    id: str
    title: str
    sample_data: bool
    evidence_origin: Literal['sample_snapshot', 'live_fetch']
    mode: Literal['live', 'mock', 'degraded']
    status: Literal['running', 'complete', 'cancelled', 'error'] = 'running'
    created_at: str
    completed_at: str | None = None
    trials: list[TrialResult] = Field(default_factory=list)
    summary: CaseSummary = Field(default_factory=CaseSummary)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None
    markdown: str | None = None


class DemoRequest(InputModel):
    force_mock: bool = False
    evidence_mode: Literal['sample_snapshot', 'live_fetch'] = 'sample_snapshot'


class TrialRequest(InputModel):
    title: str = Field(default='Citation review', min_length=3, max_length=150)
    claims: list[Claim] = Field(min_length=1, max_length=4)
    force_mock: bool = False

    @field_validator('claims')
    @classmethod
    def unique_ids(cls, values: list[Claim]) -> list[Claim]:
        if len({value.id for value in values}) != len(values):
            raise ValueError('Claim IDs must be unique within a case.')
        return values
