import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import SecretStr

from app.config import Settings
from app.courtroom import Courtroom, checked_role, constrain_ruling, try_claim, validate_evidence
from app.credibility import credibility_signals
from app.demo import demo_claims, sample_evidence
from app.llm import CourtroomAdapter
from app.models import Argument, FetchStatus, JudgeDecision, RoleResult
from app.verifier import verify_quote


def adapter(configured=False):
    return CourtroomAdapter(Settings(_env_file=None, deepseek_api_key=SecretStr('test-not-a-real-key' if configured else '')))


def judge(verdict='SUPPORTED'):
    return RoleResult(role='Judge', mode='live', content=JudgeDecision(
        verdict=verdict, confidence=0.99, ruling='The model attempts to support this submitted claim.'))


@pytest.mark.parametrize('proposal', ['SUPPORTED', 'PARTIALLY SUPPORTED', 'UNSUPPORTED', 'MISCITED'])
def test_not_found_is_immutable_even_if_judge_disagrees(proposal):
    claim = demo_claims()[1]
    source, fetched = sample_evidence(claim)
    check = verify_quote(claim.quote, fetched)
    assert check.verdict == 'NOT FOUND'
    result = constrain_ruling(check, credibility_signals(source), judge(proposal), True)
    assert result.verdict == 'MISCITED'
    assert result.basis == 'code_guard'
    assert result.proposed_verdict == proposal


def test_unreachable_never_supported():
    claim = demo_claims()[3]
    source, fetched = sample_evidence(claim)
    result = constrain_ruling(verify_quote(claim.quote, fetched), credibility_signals(source), judge(), False)
    assert result.verdict == 'UNSUPPORTED'
    assert result.confidence == 0
    assert 'unassessed' in result.ruling


def test_retraction_blocks_supported_verdict():
    claim = demo_claims()[0]
    source, fetched = sample_evidence(claim)
    source.retracted = True
    result = constrain_ruling(verify_quote(claim.quote, fetched), credibility_signals(source), judge(), False)
    assert result.verdict == 'UNSUPPORTED'
    assert result.guardrails[0].startswith('RETRACTION_LOCK')


def test_fuzzy_quote_cannot_be_treated_as_verified_support():
    claim = demo_claims()[0]
    source, fetched = sample_evidence(claim)
    check = verify_quote(claim.quote, fetched).model_copy(update={'verdict': 'PARAPHRASED', 'method': 'fuzzy_lexical'})
    result = constrain_ruling(check, credibility_signals(source), judge(), False)
    assert result.verdict == 'PARTIALLY SUPPORTED'
    assert result.confidence <= 0.6


def test_partial_context_caps_confidence():
    claim = demo_claims()[0]
    source, fetched = sample_evidence(claim)
    result = constrain_ruling(verify_quote(claim.quote, fetched), credibility_signals(source), judge(), True)
    assert result.confidence == 0.6


def test_hallucinated_argument_quote_is_withheld():
    result = RoleResult(role='Defender', mode='live', content=Argument(
        argument='This argument invents a source passage to support the claim.',
        evidence_quotes=['This imaginary passage was never in the source.']))
    validated = validate_evidence(result, 'Actual source text states something different.')
    assert validated.mode == 'error'
    assert validated.content is None
    assert 'withheld' in validated.error


async def test_role_can_repair_invalid_evidence_once():
    live = adapter(True)
    invalid = RoleResult(role='Defender', mode='live', attempts=1, content=Argument(
        argument='The source says "This invented passage was never in the source."'))
    repaired = RoleResult(role='Defender', mode='live', attempts=1, content=Argument(
        argument='The supplied passage does not establish the claim.'))
    live.complete = AsyncMock(side_effect=[invalid, repaired])
    result = await checked_role(live, 'Defender', {}, 'Actual source text.')
    assert result.content == repaired.content and result.attempts == 2
    assert 'validation_feedback' in live.complete.call_args.args[1]


@pytest.mark.parametrize('role', ['Defender', 'Judge'])
def test_invented_inline_prose_quote_is_also_withheld(role):
    prose = 'The source states "This invented passage is not in the source."'
    content = (JudgeDecision(verdict='SUPPORTED', confidence=0.9, ruling=prose) if role == 'Judge'
               else Argument(argument=prose))
    result = validate_evidence(RoleResult(role=role, mode='live', content=content), 'Actual source text.')
    assert result.mode == 'error' and result.content is None


async def test_full_sample_mock_has_correct_results_and_clear_labels():
    async with httpx.AsyncClient() as client:
        service = Courtroom(client, adapter())
        case = service.submit_demo(False, True)
        await service.tasks[case.id]
        assert case.status == 'complete'
        assert case.sample_data is True
        assert case.mode == 'mock'
        assert case.evidence_origin == 'sample_snapshot'
        assert [trial.ruling.verdict for trial in case.trials] == ['SUPPORTED', 'MISCITED', 'UNSUPPORTED', 'UNSUPPORTED']
        assert case.summary.verified == 2 and case.summary.not_found == 1
        assert case.summary.source_unreachable == 1 and case.summary.failed == 2
        assert all(trial.prosecutor.mode == 'mock' and trial.judge.mode == 'mock' for trial in case.trials)
        assert any('MOCK' in warning for warning in case.warnings)
        await service.close()


async def test_live_roles_are_ordered_and_judge_gets_both_arguments():
    live = adapter(True)
    calls = []
    async def complete(role, payload):
        calls.append(role)
        if role == 'Judge':
            assert set(payload['arguments']) == {'prosecutor', 'defender'}
            return judge()
        return RoleResult(role=role, mode='live', content=Argument(argument='A bounded argument based only on provided evidence.'))
    live.complete = complete
    claim = demo_claims()[1]
    source, fetched = sample_evidence(claim)
    result = await try_claim(claim, source, fetched, live, True, False)
    assert set(calls[:2]) == {'Prosecutor', 'Defender'} and calls[2] == 'Judge'
    assert result.ruling.verdict == 'MISCITED'
    assert result.judge.content.verdict == 'SUPPORTED'


async def test_failed_debate_cannot_create_a_supported_ruling():
    live = adapter(True)
    async def complete(role, payload):
        return judge() if role == 'Judge' else RoleResult(role=role, mode='error', error='Connection failed.')
    live.complete = complete
    claim = demo_claims()[0]
    source, fetched = sample_evidence(claim)
    result = await try_claim(claim, source, fetched, live, True, False)
    assert result.ruling.verdict == 'UNSUPPORTED'
    assert result.ruling.basis == 'unavailable'


async def test_human_can_stop_a_running_case():
    live = adapter(True)
    started = asyncio.Event()
    async def hang(role, payload):
        started.set()
        await asyncio.Event().wait()
    live.complete = hang
    async with httpx.AsyncClient() as client:
        service = Courtroom(client, live)
        case = service.submit_demo(False, True)
        await started.wait()
        result = await service.cancel(case.id)
        assert result.status == 'cancelled'
        assert result.summary.completed == 0
        assert not service.tasks or service.tasks[case.id].done()
        await service.close()


async def test_cancellation_before_task_start_is_terminal():
    async with httpx.AsyncClient() as client:
        service = Courtroom(client, adapter())
        case = service.submit_demo(False, True)
        await service.cancel(case.id)
        assert case.status == 'cancelled' and case.completed_at
        await service.close()


async def test_case_memory_and_active_work_are_bounded():
    async with httpx.AsyncClient() as client:
        service = Courtroom(client, adapter())
        first = service.submit_demo(False, True)
        second = service.submit_demo(False, True)
        with pytest.raises(RuntimeError):
            service.submit_demo(False, True)
        await service.tasks[first.id]
        second_task = service.tasks.get(second.id)
        if second_task:
            await second_task
        for _ in range(22):
            case = service.submit_demo(False, True)
            await service.tasks[case.id]
        assert len(service.cases) == 20
        assert first.id not in service.cases
        await service.close()
