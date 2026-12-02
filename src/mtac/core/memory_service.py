"""Memory service: the only path between an agent and memory (WP-P04-05; MEM-01; SEC-14; ADV-09; MAC-008).

MT-CP topics never name AGENT as their authority (the registry refuses it), so an agent cannot call a memory
topic at all. The trusted core reads and writes memory for the agent here, under an `AgentBinding` that the core
creates when it starts the agent's attempt. The binding comes from the run, never from agent text.

- **Reads:**
  - only the bound project, plus ORGANIZATION standards;
  - only PUBLIC and INTERNAL data;
  - only unexpired records;
  - EXECUTION notes of the bound run only.

  Asking for another project is refused (`cross_project_denied`, ADV-09), not answered with an empty list.
- **Writes:** an agent can only add EXECUTION notes to its own run. Notes are INTERNAL, marked untrusted, and
  expire within the EXECUTION retention (30 days, or sooner when asked). Every trusted scope is refused.
- **Retention:** `sweep` deletes expired records that are not on hold, as the trusted core.
"""
from dataclasses import dataclass
from datetime import timedelta

from mtac.domain.common import ActorKind, DataClass, check_id, check_ref
from mtac.domain.memory import RETENTION, MemoryRecord, Reader, Scope
from mtac.ports.messages import ContractError

@dataclass(frozen=True)
class AgentBinding:
    """Created by the trusted core for one agent attempt: which project and run it works in, and its id."""
    project_id: str
    run_id: str
    agent_id: str

    def __post_init__(self):
        try:
            check_id(self.project_id, 'binding.project_id')
            check_id(self.run_id, 'binding.run_id')
            check_ref(self.agent_id, 'binding.agent_id')
        except ValueError as exc:
            raise ContractError(getattr(exc, 'reason', 'invalid_binding'), 'binding') from None


class MemoryService:
    def __init__(self, memory, clock, system_id='core.memory'):
        self._memory, self._clock, self._system_id = memory, clock, check_ref(system_id, 'system_id')

    def agent_context(self, binding, project_id, *, scopes=None, text=None, limit=20):
        """What the bound agent may see in memory now."""
        if not isinstance(binding, AgentBinding):
            raise ContractError('binding_required', 'binding')
        if project_id != binding.project_id:
            raise ContractError('cross_project_denied', 'project_id')            # ADV-09
        return self._memory.search(binding.project_id, reader=Reader.AGENT, now=self._clock(), run_id=binding.run_id,
                                   scopes=scopes, text=text, limit=limit)

    def agent_note(self, binding, record_id, text, *, expires_in=None):
        """Add an untrusted EXECUTION note to the bound run."""
        if not isinstance(binding, AgentBinding):
            raise ContractError('binding_required', 'binding')
        limit = RETENTION[Scope.EXECUTION]
        if expires_in is not None and (not isinstance(expires_in, timedelta) or
                                       not timedelta(0) < expires_in <= limit):
            raise ContractError('invalid_expiry', 'expires_in')
        now = self._clock()
        record = MemoryRecord(record_id, Scope.EXECUTION, binding.project_id, text, DataClass.INTERNAL,
                              ActorKind.AGENT, binding.agent_id, now, now + (expires_in or limit),
                              run_id=binding.run_id)
        return self._memory.put(record, actor_kind=ActorKind.AGENT, actor_id=binding.agent_id,
                                project_id=binding.project_id, run_id=binding.run_id)

    def agent_write(self, binding, record):
        """An agent proposing a record of any scope: allowed only for its own-run EXECUTION notes."""
        if not isinstance(binding, AgentBinding):
            raise ContractError('binding_required', 'binding')
        return self._memory.put(record, actor_kind=ActorKind.AGENT, actor_id=binding.agent_id,
                                project_id=binding.project_id, run_id=binding.run_id)

    def system_put(self, record, project_id, run_id=None):
        """The trusted core writes PROJECT_SSOT, RESEARCH or EXECUTION records."""
        return self._memory.put(record, actor_kind=ActorKind.SYSTEM, actor_id=self._system_id, project_id=project_id,
                                run_id=run_id)

    def sweep(self):
        return self._memory.sweep(self._clock(), actor_id=self._system_id)
