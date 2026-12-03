"""Lesson service: proposing and promoting lessons (WP-P04-06; INT-11; MEM-02; SEC-15).

- **Agents propose only:** an agent proposes a lesson for its bound project and run (`AgentBinding`, created by
  the core). The candidate is INTERNAL and its origin is the run. An agent cannot promote, quarantine or reject.
- **Evidence is looked up here, by the trusted core, in the same project:**
  - FINDING: the stored support class of the finding (`finding_support`), which must be A or B;
  - KNOWLEDGE: the current knowledge record, which must be trusted now (`trusted_now`: VERIFIED or APPROVED,
    bound to its version and hash, and fresh for the observed versions).
  A finding or record of another project is not found (`unknown_finding` / `knowledge_not_trusted`).
- **Owner actions** (promote with an approval, reject) take an `Actor` of kind OWNER.
"""
from mtac.core.memory_service import AgentBinding
from mtac.domain.common import Actor, ActorKind, DataClass, check_ref
from mtac.domain.lessons import EvidenceKind, LessonCandidate
from mtac.domain.research import trusted_now
from mtac.ports.messages import ContractError


class LessonService:
    def __init__(self, lessons, research, clock, system_id='core.lessons'):
        self._lessons, self._research, self._clock = lessons, research, clock
        self._system_id = check_ref(system_id, 'system_id')

    def agent_propose(self, binding, candidate_id, text, *, tx=None):
        """An agent proposes a lesson learned in its run. Returns the first event (PROPOSED or QUARANTINED)."""
        if not isinstance(binding, AgentBinding):
            raise ContractError('binding_required', 'binding')
        cand = self._candidate(LessonCandidate, binding.project_id, candidate_id, text, DataClass.INTERNAL,
                               ActorKind.AGENT, binding.agent_id, 'run:' + binding.run_id)
        return self._lessons.propose(cand, actor_kind=ActorKind.AGENT, actor_id=binding.agent_id,
                                     project_id=binding.project_id, tx=tx)

    def propose(self, actor, project_id, candidate_id, text, *, origin_ref, data_class=DataClass.INTERNAL, tx=None):
        """The owner or the trusted core proposes a lesson."""
        actor = self._trusted(actor)
        cand = self._candidate(LessonCandidate, project_id, candidate_id, text, data_class, actor.kind, actor.id,
                               origin_ref)
        return self._lessons.propose(cand, actor_kind=actor.kind, actor_id=actor.id, project_id=project_id, tx=tx)

    def promote(self, actor, project_id, candidate_id, evidence, *, memory_id, observed_versions=None, tx=None):
        """Promote with evidence. FINDING and KNOWLEDGE evidence is checked against this project's records."""
        actor = self._trusted(actor)
        now = self._clock()
        support, knowledge_trusted, flagged = None, False, False
        kind = getattr(evidence, 'kind', None)
        if kind is EvidenceKind.FINDING:
            support = self._research.finding_support(project_id, evidence.ref, tx=tx)
            flagged = bool(self._research.finding_flags(project_id, evidence.ref, tx=tx))
        elif kind is EvidenceKind.KNOWLEDGE:
            rec = self._research.knowledge(project_id, evidence.ref, tx=tx)
            knowledge_trusted = rec is not None and trusted_now(rec, now, observed_versions or {})
        return self._lessons.promote(project_id, candidate_id, actor_kind=actor.kind, actor_id=actor.id,
                                     evidence=evidence, memory_id=memory_id, now=now, support=support,
                                     knowledge_trusted=knowledge_trusted, flagged=flagged, tx=tx)

    def quarantine(self, actor, project_id, candidate_id, reason, *, tx=None):
        actor = self._trusted(actor)
        return self._lessons.quarantine(project_id, candidate_id, actor_kind=actor.kind, actor_id=actor.id,
                                        reason=reason, now=self._clock(), tx=tx)

    def reject(self, actor, project_id, candidate_id, reason, *, tx=None):
        actor = self._trusted(actor)
        return self._lessons.reject(project_id, candidate_id, actor_kind=actor.kind, actor_id=actor.id,
                                    reason=reason, now=self._clock(), tx=tx)

    def view(self, project_id, candidate_id, *, tx=None):
        """(candidate or None, events) of this project, for a scoped reader."""
        cand = self._lessons.candidate(project_id, candidate_id, tx=tx)
        return cand, (self._lessons.events(project_id, candidate_id, tx=tx) if cand is not None else ())

    def system(self):
        return Actor(ActorKind.SYSTEM, self._system_id)

    @staticmethod
    def _trusted(actor):
        if not isinstance(actor, Actor) or actor.kind is ActorKind.AGENT:
            raise ContractError('trusted_role_required', 'actor')
        return actor

    def _candidate(self, cls, *args):
        try:
            return cls(*args, self._clock())
        except ValueError as exc:
            raise ContractError(getattr(exc, 'reason', 'invalid_candidate'), getattr(exc, 'subject', None)) from None
