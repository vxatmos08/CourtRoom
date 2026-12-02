"""Evidence -> code quote check -> adversarial arguments -> constrained ruling."""
import asyncio
import re
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from uuid import uuid4

import httpx

from app.credibility import credibility_signals
from app.demo import demo_claims, sample_evidence
from app.fetcher import BlockedURL, fetch_source, resolve_input
from app.llm import CourtroomAdapter
from app.models import (Argument, CaseFile, CaseSummary, Claim, Credibility, FetchResult,
                        JudgeDecision, QuoteResult, RoleResult, Ruling, Source, TrialResult)
from app.verifier import normalize_with_positions, verify_quote

INVALID_EVIDENCE = 'Model cited a passage not present in its source context; response withheld.'


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def evidence_context(fetched: FetchResult, quote: QuoteResult) -> tuple[str, bool]:
    # Include the matched passage even if it occurs late in a long document.
    start = max(0, (quote.start or 0) - 3000)
    end = min(len(fetched.text), max(start + 10000, (quote.end or 0) + 2000))
    return fetched.text[start:end], fetched.truncated or start > 0 or end < len(fetched.text)


def validate_evidence(result: RoleResult, context: str) -> RoleResult:
    if result.content is None:
        return result
    normalized, _ = normalize_with_positions(context)
    prose = result.content.ruling if isinstance(result.content, JudgeDecision) else result.content.argument
    # Also inspect prose in case the model disobeys the structured quotation instruction.
    inline_quotes = re.findall(r'["“]([^"”]{12,})["”]', prose)
    for quote in [*result.content.evidence_quotes, *inline_quotes]:
        needle, _ = normalize_with_positions(quote)
        if len(needle) < 12 or needle not in normalized:
            return RoleResult(role=result.role, mode='error', attempts=result.attempts,
                              error=INVALID_EVIDENCE)
    return result


async def checked_role(adapter: CourtroomAdapter, role: str, payload: dict, context: str) -> RoleResult:
    result = validate_evidence(await adapter.complete(role, payload), context)
    if result.error != INVALID_EVIDENCE:
        return result
    retry_payload = {**payload, 'validation_feedback': (
        'A quotation in the first response failed source verification. '
        'Use your own words without quotation marks and leave evidence_quotes empty.'
    )}
    repaired = validate_evidence(await adapter.complete(role, retry_payload), context)
    return repaired.model_copy(update={'attempts': result.attempts + repaired.attempts})


def constrain_ruling(quote: QuoteResult, credibility: Credibility, judge: RoleResult,
                     context_truncated: bool, debate_failed: bool = False) -> Ruling:
    proposal = judge.content if isinstance(judge.content, JudgeDecision) else None
    proposed = proposal.verdict if proposal else None
    if quote.verdict == 'NOT FOUND':
        return Ruling(verdict='MISCITED', confidence=1, basis='code_guard', proposed_verdict=proposed,
                      ruling='The code verifier did not find the quoted wording in the checked source text. '
                             'This citation is MISCITED within that scope. This does not establish that the claim itself is false '
                             'or that the wording is absent from inaccessible portions.',
                      guardrails=['NOT_FOUND_LOCK: model cannot override the code quote result.'])
    if quote.verdict == 'SOURCE UNREACHABLE':
        return Ruling(verdict='UNSUPPORTED', confidence=0, basis='code_guard', proposed_verdict=proposed,
                      ruling='The source could not be read. Source support is unassessed; no conclusion about the truth of the claim is justified.',
                      guardrails=['UNREACHABLE_LOCK: no source support can be asserted without readable evidence.'])
    if credibility.retraction_flag is True:
        return Ruling(verdict='UNSUPPORTED', confidence=0.2, basis='code_guard', proposed_verdict=proposed,
                      ruling='The supplied metadata flags this work as retracted. A matching passage cannot establish reliable source support.',
                      guardrails=['RETRACTION_LOCK: retracted evidence cannot receive a supporting verdict.'])
    if proposal is None or judge.mode == 'error' or debate_failed:
        return Ruling(verdict='UNSUPPORTED', confidence=0, basis='unavailable', proposed_verdict=proposed,
                      ruling='The semantic review could not be completed reliably. The quote result remains valid, but claim support is unassessed.',
                      guardrails=['MODEL_FAILURE: incomplete or invalid debate cannot establish support.'])
    final = Ruling(verdict=proposal.verdict, confidence=proposal.confidence, ruling=proposal.ruling,
                   basis='mock' if judge.mode == 'mock' else 'model', proposed_verdict=proposed)
    if quote.verdict == 'PARAPHRASED' and final.verdict == 'SUPPORTED':
        final.verdict = 'PARTIALLY SUPPORTED'
        final.confidence = min(final.confidence, 0.6)
        final.basis = 'code_guard'
        final.guardrails.append('FUZZY_LIMIT: lexical overlap is not a verified quotation or proof of equivalent meaning.')
    if context_truncated:
        final.confidence = min(final.confidence, 0.6)
        final.guardrails.append('LIMITED_CONTEXT: confidence capped at 0.6; only the supplied excerpt/context was assessed.')
    return final


def mock_roles(claim: Claim, quote: QuoteResult, sample: bool) -> tuple[RoleResult, RoleResult, RoleResult]:
    # These are scripts, never presented as model responses or fresh research.
    valid_sample = sample and claim.id == 'power-and-bias' and quote.verdict == 'VERIFIED'
    overclaim = sample and claim.id == 'overclaim'
    prosecutor = ('The quotation exists but does not prove that every result is false.' if overclaim else
                  'Only a short excerpt is available; it cannot establish a universal claim.' if valid_sample else
                  'The checked evidence does not substantiate the submitted quotation or claim.')
    defender = ('The excerpt directly mentions study power and bias as factors in the probability of a true claim.' if valid_sample else
                'A real quotation exists, but the universal conclusion exceeds its wording.' if overclaim else
                'No stronger defense is available from the supplied evidence; missing text must not be invented.')
    decision = JudgeDecision(verdict='SUPPORTED' if valid_sample else 'UNSUPPORTED', confidence=0.6 if valid_sample else 0.1,
                             ruling=('MOCK SCRIPT: The limited sample excerpt supports the narrow statement about study power and bias; this is not a live model judgment.'
                                     if valid_sample else
                                     'MOCK SCRIPT: The evidence does not justify this claim. No live semantic model evaluation was performed.'))
    return (RoleResult(role='Prosecutor', mode='mock', content=Argument(argument='MOCK SCRIPT: ' + prosecutor)),
            RoleResult(role='Defender', mode='mock', content=Argument(argument='MOCK SCRIPT: ' + defender)),
            RoleResult(role='Judge', mode='mock', content=decision))


async def try_claim(claim: Claim, source: Source, fetched: FetchResult, adapter: CourtroomAdapter,
                    sample: bool, mock: bool) -> TrialResult:
    quote = await asyncio.to_thread(verify_quote, claim.quote, fetched)
    credibility = credibility_signals(source)
    context, truncated = evidence_context(fetched, quote)
    trace = ['Evidence loaded: ' + ('sample snapshot' if sample else 'live fetch'),
             'Code quote verdict: ' + quote.verdict, 'Credibility signals computed (metadata heuristic)']
    if mock:
        prosecutor, defender, judge = mock_roles(claim, quote, sample)
        trace.append('MOCK: scripted roles; zero model calls')
    else:
        payload = {'claim': claim.model_dump(), 'source': source.model_dump(mode='json'),
                   'source_context': context, 'context_is_partial': truncated,
                   'sample_snapshot': sample, 'quote_check': quote.model_dump(),
                   'credibility_signals': credibility.model_dump()}
        prosecutor, defender = await asyncio.gather(checked_role(adapter, 'Prosecutor', payload, context),
                                                     checked_role(adapter, 'Defender', payload, context))
        trace.append('Prosecutor and Defender completed; their cited passages checked in code')
        payload['arguments'] = {'prosecutor': prosecutor.model_dump(), 'defender': defender.model_dump()}
        judge = await checked_role(adapter, 'Judge', payload, context)
        trace.append('Judge weighed arguments; cited passages checked in code')
    ruling = constrain_ruling(quote, credibility, judge, truncated,
                              debate_failed=prosecutor.mode == 'error' or defender.mode == 'error')
    trace.extend(ruling.guardrails)
    trace.append('Final verdict: ' + ruling.verdict)
    return TrialResult(claim=claim, source=source, fetched=fetched, credibility=credibility,
                       quote_check=quote, evidence_origin='sample_snapshot' if sample else 'live_fetch',
                       context_truncated=truncated, prosecutor=prosecutor, defender=defender,
                       judge=judge, ruling=ruling, trace=trace)


def summarize(case: CaseFile, total: int) -> CaseSummary:
    counts = Counter(trial.quote_check.verdict for trial in case.trials)
    return CaseSummary(total=total, completed=len(case.trials), verified=counts['VERIFIED'],
                       paraphrased=counts['PARAPHRASED'], not_found=counts['NOT FOUND'],
                       source_unreachable=counts['SOURCE UNREACHABLE'],
                       failed=counts['NOT FOUND'] + counts['SOURCE UNREACHABLE'],
                       verdicts=dict(Counter(trial.ruling.verdict for trial in case.trials)))


class Courtroom:
    """Bounded, process-local case memory. Cases are cancellable and never posted publicly."""
    def __init__(self, client: httpx.AsyncClient, adapter: CourtroomAdapter):
        self.client = client
        self.adapter = adapter
        self.cases: OrderedDict[str, CaseFile] = OrderedDict()
        self.tasks: dict[str, asyncio.Task] = {}

    def submit(self, title: str, claims: list[Claim], sample: bool, snapshot: bool, force_mock: bool) -> CaseFile:
        if sum(case.status == 'running' for case in self.cases.values()) >= 2:
            raise RuntimeError('Two cases are already running. Wait or cancel one before starting another.')
        while len(self.cases) >= 20:
            removable = next(key for key, value in self.cases.items() if value.status != 'running')
            self.cases.pop(removable)
        mock = force_mock or not self.adapter.configured
        case = self._new_case(title, claims, sample, snapshot, mock)
        self.cases[case.id] = case
        task = asyncio.create_task(self._run(case, claims, snapshot, mock))
        self.tasks[case.id] = task
        task.add_done_callback(lambda _: self.tasks.pop(case.id, None))
        return case

    async def run_hosted(self, title: str, claims: list[Claim], sample: bool, snapshot: bool) -> CaseFile:
        case = self._new_case(title, claims, sample, snapshot, mock=True)
        await self._run(case, claims, snapshot, mock=True)
        return case

    @staticmethod
    def _new_case(title: str, claims: list[Claim], sample: bool, snapshot: bool, mock: bool) -> CaseFile:
        warnings = []
        if mock:
            warnings.append('MOCK MODE: scripted roles. No model requests are made.')
        if snapshot:
            warnings.append('SAMPLE SNAPSHOT: bundled excerpt and metadata; no fresh source fetch. NOT FOUND applies only to the checked excerpt.')
        case = CaseFile(id=uuid4().hex, title=title, sample_data=sample,
                        evidence_origin='sample_snapshot' if snapshot else 'live_fetch',
                        mode='mock' if mock else 'live', created_at=now(), warnings=warnings,
                        summary=CaseSummary(total=len(claims)))
        return case

    def submit_demo(self, force_mock: bool, snapshot: bool) -> CaseFile:
        return self.submit('Can we trust a published claim? (sample)', demo_claims(), True, snapshot, force_mock)

    async def _run(self, case: CaseFile, claims: list[Claim], snapshot: bool, mock: bool):
        try:
            cache: dict[str, tuple[Source, FetchResult]] = {}
            for claim in claims:
                if claim.citation not in cache:
                    if snapshot:
                        cache[claim.citation] = sample_evidence(claim)
                    else:
                        fetched = await fetch_source(claim.citation, self.client)
                        try:
                            url = resolve_input(claim.citation)
                            # Never trust user-supplied credibility claims. Live web metadata stays unknown.
                            source = Source(id=url, title=fetched.title or 'Cited source (metadata unverified)',
                                            url=url, provider='web')
                        except (BlockedURL, ValueError):
                            # Invalid citations are accepted as failed fetch evidence, never dereferenced.
                            source = Source(id='invalid-citation', title='Invalid or blocked citation',
                                            url='https://invalid.invalid/', provider='web')
                        cache[claim.citation] = source, fetched
                source, fetched = cache[claim.citation]
                trial = await try_claim(claim, source, fetched, self.adapter, snapshot, mock)
                case.trials.append(trial)
                case.summary = summarize(case, len(claims))
                if any(role.mode == 'error' for role in (trial.prosecutor, trial.defender, trial.judge)):
                    case.mode = 'degraded'
                    if 'One or more model roles failed; inspect per-role errors. No mock substitution.' not in case.warnings:
                        case.warnings.append('One or more model roles failed; inspect per-role errors. No mock substitution.')
            case.status = 'complete'
        except asyncio.CancelledError:
            case.status = 'cancelled'
            case.warnings.append('Stopped by human; incomplete trials are not counted in the summary.')
        except Exception:
            case.status = 'error'
            case.error = 'Courtroom processing failed; incomplete results must not be treated as a completed review.'
        finally:
            case.completed_at = now()

    async def cancel(self, case_id: str) -> CaseFile | None:
        case = self.cases.get(case_id)
        task = self.tasks.get(case_id)
        if case and task and case.status == 'running':
            case.status = 'cancelled'
            case.completed_at = now()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return case

    async def close(self):
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.adapter.close()
