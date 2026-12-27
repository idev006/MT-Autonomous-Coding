"""Engineering engine (WP-P06-05; TD-005 items 1–3 and R10; ROLE_CONTRACTS Developer: "frozen task → candidate/diff,
diagnostic claims; restricted workspace only").

`engineering.implement` takes the task brief and runs it through the context port `gateway.run`, which the core
pre-bound to this attempt's contract, run, workspace and required capabilities (R10): the engine cannot choose
another workspace, provider or contract. It returns a proposal describing the provider outcome. It captures nothing,
verifies nothing, publishes nothing and writes no state; the core does those steps and trusts its own record of the
provider run, not this proposal (an engine cannot certify its own work).
"""
from mtac.ports.engine import EngineDescriptor, EngineOutcome, EngineResult
from mtac.ports.messages import ContractError, ErrorClass, ErrorInfo
from mtac.ports.provider import ProviderResult, ProviderStatus

ENGINE_ID = 'engineering'
OPERATION = 'engineering.implement'
SCHEMA_VERSION = 1
MAX_BRIEF = 20000


class EngineeringEngine:
    def describe(self):
        return EngineDescriptor(ENGINE_ID, '1.0.0', {OPERATION: SCHEMA_VERSION})

    def execute(self, request, ctx):
        p = request.payload
        task_id, attempt_id, brief = p.get('task_id'), p.get('attempt_id'), p.get('brief')
        if set(p) != {'task_id', 'attempt_id', 'brief'} or not all(isinstance(x, str) and x for x in (
                task_id, attempt_id, brief)) or len(brief) > MAX_BRIEF:
            return self._failed(request, 'engineering.invalid_request')
        run = ctx.ports.get('gateway.run')
        if run is None:
            return self._failed(request, 'engineering.no_gateway_port')
        if ctx.token.cancelled:
            return EngineResult(request.execution_id, EngineOutcome.CANCELLED,
                                error=ErrorInfo('engineering.cancelled', ErrorClass.BLOCKED, 'Cancelled.'))
        try:
            result = run(brief, ctx.token)
        except ContractError as exc:
            return self._failed(request, 'engineering.gateway_refused', exc.reason)
        if not isinstance(result, ProviderResult):
            return self._failed(request, 'engineering.invalid_provider_result')
        proposal = {'kind': 'provider_outcome', 'task_id': task_id, 'attempt_id': attempt_id,
                    'status': result.status.value, 'session_ref': result.session_id}
        if result.status is ProviderStatus.CANCELLED:
            return EngineResult(request.execution_id, EngineOutcome.CANCELLED, proposals=(proposal,),
                                error=ErrorInfo('engineering.cancelled', ErrorClass.BLOCKED, 'Cancelled.'))
        if result.status is not ProviderStatus.COMPLETED:
            return EngineResult(request.execution_id, EngineOutcome.FAILED, proposals=(proposal,),
                                error=ErrorInfo('engineering.provider_' + result.status.value.lower(),
                                                ErrorClass.BLOCKED, 'The provider run did not complete.'))
        return EngineResult(request.execution_id, EngineOutcome.SUCCEEDED, proposals=(proposal,))

    @staticmethod
    def _failed(request, code, detail=None):
        return EngineResult(request.execution_id, EngineOutcome.FAILED,
                            diagnostics=(detail,) if detail else (),
                            error=ErrorInfo(code, ErrorClass.FATAL, 'The engineering request was refused.'))
