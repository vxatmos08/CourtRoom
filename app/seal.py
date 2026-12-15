"""Seal citation reports so the server can trust them when the page sends them back.

/check returns citations; the page later sends one back to /quotes or /argue. Without a seal, a caller could edit
it first: point it at another case's opinions, mark a quotation verified, or claim a check passed. The seal is an
HMAC over the citation's JSON, made with a key only the server knows, so any edit is refused."""
import hashlib
import hmac
import os
import secrets

from app.models import CitationReport


def key_from(signing_key: str, courtlistener_token: str) -> bytes:
    # SIGNING_KEY if set; otherwise derived from the CourtListener token, which every instance of a deployment
    # shares. With neither, a random key: seals then last only as long as the process, which is fine with no checks.
    if signing_key:
        return signing_key.encode()
    if courtlistener_token:
        return hashlib.sha256(b'courtroom-seal:' + courtlistener_token.encode()).digest()
    return secrets.token_bytes(32)


def _digest(key: bytes, citation: CitationReport) -> str:
    body = citation.model_dump_json(exclude={'seal'}).encode()
    return hmac.new(key, body, hashlib.sha256).hexdigest()


def seal(key: bytes, citation: CitationReport) -> CitationReport:
    citation.seal = _digest(key, citation)
    return citation


def sealed(key: bytes, citation: CitationReport) -> bool:
    return bool(citation.seal) and hmac.compare_digest(citation.seal, _digest(key, citation))
