"""Optional per-citation review: Prosecutor and Defender argue whether the opinion supports the
brief's proposition, the Judge rules, and code checks every passage they quote and caps the ruling."""
import asyncio
import re

from app.courtlistener import CourtListener, CourtListenerError
from app.llm import CourtroomAdapter
from app.models import ArgueRequest, ArgueResult, FetchStatus, JudgeDecision, RoleResult, Ruling
from app.verifier import normalize_with_positions

INVALID_EVIDENCE = 'Model cited a passage not present in the opinion excerpts; response withheld.'
CHUNK = 1600
MAX_CHUNKS = 7
STOP = {'that', 'this', 'with', 'from', 'have', 'which', 'were', 'when', 'where', 'there', 'their', 'shall', 'would',
        'could', 'should', 'court', 'courts', 'held', 'holds', 'case', 'under', 'into', 'than', 'also', 'such', 'been',
        'only', 'must', 'does', 'because', 'about', 'these', 'those', 'other', 'upon', 'thus', 'here', 'whether'}


def words(text: str) -> set[str]:
    return {word for word in re.findall(r'[a-z]{4,}', text.lower()) if word not in STOP}


def relevant_context(opinion: str, proposition: str) -> tuple[str, bool]:
    """The opinion's passages that share the most words with the proposition, in their original order."""
    if len(opinion) <= CHUNK * MAX_CHUNKS:
        return opinion, False
    wanted = words(proposition)
    chunks = [opinion[start:start + CHUNK] for start in range(0, len(opinion), CHUNK)]
    ranked = sorted(range(len(chunks)), key=lambda index: (-len(words(chunks[index]) & wanted), index))
    keep = sorted(set([0, *ranked[:MAX_CHUNKS - 1]]))
    return '\n[…]\n'.join(chunks[index] for index in keep), True


def validate_evidence(result: RoleResult, context: str) -> RoleResult:
    if result.content is None:
        return result
    normalized, _ = normalize_with_positions(context)
    prose = result.content.ruling if isinstance(result.content, JudgeDecision) else result.content.argument
    # Also inspect prose in case the model disobeys the no-quotation-marks instruction.
    # Quoted text in any style must come from the opinion: double, curly single, guillemets, or plain single quotes.
    inline = [*re.findall(r'["“]([^"”]{12,})["”]', prose), *re.findall(r'‘([^‘’]{12,})’', prose),
              *re.findall(r'«\s*([^«»]{12,}?)\s*»', prose), *re.findall(r"(?:^|\s)'([^']{12,})'(?=[\s.,;:!?)]|$)", prose)]
    for quote in [*result.content.evidence_quotes, *inline]:
        needle, _ = normalize_with_positions(quote)
        if len(needle) < 12 or needle not in normalized:
            return RoleResult(role=result.role, mode='error', attempts=result.attempts, error=INVALID_EVIDENCE)
    return result


async def checked_role(adapter: CourtroomAdapter, role: str, payload: dict, context: str) -> RoleResult:
    result = validate_evidence(await adapter.complete(role, payload), context)
    if result.error != INVALID_EVIDENCE:
        return result
    retry = {**payload, 'validation_feedback': ('A quotation in the first response is not in the opinion excerpts. '
                                                 'Use your own words without quotation marks and leave evidence_quotes empty.')}
    repaired = validate_evidence(await adapter.complete(role, retry), context)
    return repaired.model_copy(update={'attempts': result.attempts + repaired.attempts})


def constrain(request: ArgueRequest, judge: RoleResult, partial: bool, failed: bool) -> Ruling:
    proposal = judge.content if isinstance(judge.content, JudgeDecision) else None
    proposed = proposal.verdict if proposal else None
    if 'NOT FOUND' in request.quote_verdicts:
        return Ruling(verdict='MISCITED', confidence=1, basis='code_guard', proposed_verdict=proposed,
                      ruling='At least one quotation is not in the opinion, so the brief misquotes this case whatever the opinion otherwise says.',
                      guardrails=['NOT_FOUND_LOCK: the model cannot override a quotation the code did not find.'])
    if proposal is None or judge.mode == 'error' or failed:
        return Ruling(verdict='UNSUPPORTED', confidence=0, basis='unavailable', proposed_verdict=proposed,
                      ruling='The review could not be completed reliably, so support for the proposition is unassessed.',
                      guardrails=['MODEL_FAILURE: an incomplete or invalid review cannot establish support.'])
    ruling = Ruling(verdict=proposal.verdict, confidence=proposal.confidence, ruling=proposal.ruling,
                    basis='model', proposed_verdict=proposed)
    if 'PARAPHRASED' in request.quote_verdicts and ruling.verdict == 'SUPPORTED':
        ruling.verdict, ruling.basis = 'PARTIALLY SUPPORTED', 'code_guard'
        ruling.confidence = min(ruling.confidence, 0.6)
        ruling.guardrails.append('FUZZY_LIMIT: a near-quotation is not an exact one.')
    if partial:
        ruling.confidence = min(ruling.confidence, 0.6)
        ruling.guardrails.append('LIMITED_CONTEXT: only excerpts of a long opinion were read; confidence capped at 0.6.')
    return ruling


async def argue(request: ArgueRequest, courtlistener: CourtListener, adapter: CourtroomAdapter) -> ArgueResult:
    cluster = await courtlistener.cluster(request.cluster_id)
    opinion = await courtlistener.opinion_text(cluster)
    if opinion.status != FetchStatus.OK:
        raise CourtListenerError('The opinion text is not available, so there is nothing to argue from.', 404)
    context, partial = relevant_context(opinion.text, request.proposition)
    payload = {'proposition': request.proposition, 'citation': request.citation,
               'case_name': cluster.get('case_name'), 'opinion_context': context,
               'context_is_partial': partial, 'quote_checks': request.quote_verdicts}
    prosecutor, defender = await asyncio.gather(checked_role(adapter, 'Prosecutor', payload, context),
                                                checked_role(adapter, 'Defender', payload, context))
    payload['arguments'] = {'prosecutor': prosecutor.model_dump(), 'defender': defender.model_dump()}
    judge = await checked_role(adapter, 'Judge', payload, context)
    ruling = constrain(request, judge, partial, prosecutor.mode == 'error' or defender.mode == 'error')
    note = ('Read the passages of the opinion that share the most words with the proposition.' if partial
            else 'Read the whole opinion.')
    return ArgueResult(cluster_id=request.cluster_id, case_name=str(cluster.get('case_name') or ''),
                       context_note=note, prosecutor=prosecutor, defender=defender, judge=judge, ruling=ruling)
