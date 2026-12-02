"""Render an evidence report without interpreting user content as Markdown."""
import re

from app.models import CaseFile


def plain(value: str) -> str:
    return re.sub(r'([\\`*_{}\[\]()#+.!|<>~\-])', r'\\\1', ' '.join(value.split()))


def case_markdown(case: CaseFile) -> str:
    summary = case.summary
    lines = [
        f'# {plain(case.title)}', '',
        f'- Status: {case.status}',
        f'- Model mode: {case.mode}',
        f'- Evidence: {"bundled sample snapshot" if case.evidence_origin == "sample_snapshot" else "live source fetch"}',
        f'- Claims reviewed: {summary.completed} of {summary.total}',
        f'- Quote checks: {summary.verified} verified, {summary.paraphrased} similar, '
        f'{summary.not_found} not found, {summary.source_unreachable} unreachable',
    ]
    if case.sample_data:
        lines.append('- Sample case with synthetic claims and citations for demonstration.')
    lines.extend(f'- {plain(warning)}' for warning in case.warnings)
    if case.error:
        lines.append(f'- Error: {plain(case.error)}')
    for number, trial in enumerate(case.trials, 1):
        quote = trial.quote_check
        lines.extend([
            '', f'## Claim {number}', '', plain(trial.claim.claim), '',
            f'- Citation: {plain(trial.claim.citation)}',
            f'- Source: {plain(trial.source.title)} ({trial.fetched.status})',
            f'- Credibility: {trial.credibility.score}/100 (metadata heuristic)',
            f'- Submitted quote: {plain(trial.claim.quote)}',
            f'- Quote check: **{quote.verdict}**. {plain(quote.explanation)}',
        ])
        if quote.matched_passage is not None:
            lines.extend(['', f'> {plain(quote.matched_passage)}', '',
                          f'Character offsets: [{quote.start}, {quote.end}).'])
        for role in (trial.prosecutor, trial.defender):
            argument = getattr(role.content, 'argument', None)
            lines.extend(['', f'### {role.role} ({role.mode})', '',
                          plain(argument or role.error or 'Unavailable.')])
        lines.extend(['', f'### Judge · {trial.ruling.verdict}', '',
                      plain(trial.ruling.ruling),
                      f'Confidence: {trial.ruling.confidence:.0%} · Basis: {plain(trial.ruling.basis)}'])
        lines.extend(f'- {plain(guard)}' for guard in trial.ruling.guardrails)
    return '\n'.join(lines) + '\n'
