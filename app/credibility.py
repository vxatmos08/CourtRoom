from urllib.parse import urlsplit

from app.models import Credibility, Source

WEB_DOMAINS = (
    'nih.gov', 'cdc.gov', 'nasa.gov', 'who.int', 'nature.com', 'science.org',
    'sciencedirect.com', 'springer.com', 'wiley.com', 'plos.org', 'bmj.com',
    'thelancet.com', 'reuters.com', 'apnews.com', 'bbc.com', 'bbc.co.uk',
)


def allowed_web_domain(url: str) -> bool:
    host = (urlsplit(url).hostname or '').lower().rstrip('.')
    return host.endswith(('.edu', '.gov')) or any(
        host == domain or host.endswith('.' + domain) for domain in WEB_DOMAINS
    )


def credibility_signals(source: Source) -> Credibility:
    host = (urlsplit(str(source.url)).hostname or '').lower()
    domain_type = ('government' if host.endswith('.gov') else
                   'academic' if host.endswith('.edu') else
                   'scholarly_registry' if host in ('doi.org', 'openalex.org') else
                   'allowlisted_publisher' if allowed_web_domain(str(source.url)) else
                   'other_public_domain')
    score = 20
    reasons = ['Source metadata only; the source text still needs to be fetched and checked.']
    if source.provider in ('openalex', 'crossref'):
        score += 15
        reasons.append('Indexed by a scholarly registry; indexing does not establish peer review.')
    if domain_type in ('government', 'academic', 'allowlisted_publisher'):
        score += 15
        reasons.append('Domain is in the curated research allowlist.')
    if source.doi:
        score += 10
        reasons.append('DOI recorded in supplied metadata; this score does not independently verify registration.')
    if source.venue:
        score += 10
        reasons.append('Publication venue is recorded.')
    if source.peer_reviewed is True:
        score += 10
        reasons.append('Peer review explicitly indicated in supplied metadata.')
    elif source.peer_reviewed is None:
        reasons.append('Peer-review status unknown; journal article type is not proof of peer review.')
    if source.citation_count is not None:
        score += min(15, int(source.citation_count ** 0.5))
        reasons.append('Citation count recorded; counts vary by field and age.')
    if source.retracted is True:
        score = 0
        reasons.append('Retraction flag: do not use this work as reliable support.')
    elif source.retracted is None:
        reasons.append('Retraction status unknown; no claim of clearance is made.')
    else:
        reasons.append('Registry does not currently flag retraction; this is not a guarantee.')
    return Credibility(
        domain=host, domain_type=domain_type, publisher=source.publisher,
        venue=source.venue, peer_reviewed=source.peer_reviewed,
        citation_count=source.citation_count, publication_year=source.year,
        retraction_flag=source.retracted, score=score, reasons=reasons,
    )
