from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class InputModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class SearchRequest(InputModel):
    query: str = Field(min_length=3, max_length=500)
    limit: int = Field(default=6, ge=1, le=15)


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
    provider: Literal['openalex', 'crossref', 'tavily']
    doi: str | None = Field(default=None, max_length=500)
    publisher: str | None = Field(default=None, max_length=1000)
    venue: str | None = Field(default=None, max_length=1000)
    year: int | None = Field(default=None, ge=1500, le=2200)
    citation_count: int | None = Field(default=None, ge=0)
    work_type: str | None = Field(default=None, max_length=100)
    peer_reviewed: bool | None = None
    retracted: bool | None = None
    snippet: str = Field(default='', max_length=5000)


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
