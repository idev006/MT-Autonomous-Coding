"""Research workflow service (WP-P04-07; blueprint §5 Research workflow; INT-05, MAC-003).

The trusted core drives research here: gap → precise question → sources → assessment → comparison → finding →
review → approved knowledge, ADR input or blocker. The rules are in `mtac.domain.research` and
`mtac.domain.research_workflow`; the facade (`research.*` topics) and the CLI call these methods.

- **Every method runs in the caller's transaction (`tx`)**, so a step, its records, the facade receipt and events
  commit together. A refusal that was recorded (a URL denial, a budget blocker) is raised as `RecordedRefusal`: the
  caller commits the record and reports the refusal.
- **Actors:** the owner or the trusted core (`Actor` of kind OWNER or SYSTEM). An agent never drives research;
  it can at most propose text that enters as an AI_PROPOSED (class F) source elsewhere.
- **Sources** come only from the trusted fetcher (offline replay; live egress needs owner decision 2) or from a
  document the owner imports. The class is assigned by rule. The project's source rules, fetch policy and
  protected values come from trusted settings, never from a request.
- **Budget:** each acquisition attempt is checked first (`check_budget`). If it would exceed a bound, the question
  is closed as a BLOCKER naming the bound, that is kept, and the attempt is refused (`budget_exhausted`).
- **Assessment and comparison** are computed, never claimed: per source its class, origin, host, license, version
  and heuristic flags; per finding its kind, support class, cited sources and flags.
- **Knowledge:** proposed from the question's findings, then reviewed, verified with evidence (a `verification:`
  reference, or A/B support of every finding with no flagged citation), and APPROVED only by the owner.
- **Questions** are screened before they are stored: no protected value, credential, local path or e-mail address.
"""
from dataclasses import dataclass

from mtac.domain.common import Actor, ActorKind, DomainError, check_ref
from mtac.domain.fetch import FetchPolicy
from mtac.domain.research import (K, Finding, FindingKind, KnowledgeRecord, Origin, ResearchBudget,
                                  ResearchQuestion, SourceRules, freshness, register_source, revalidate, span_of,
                                  transition, trusted_now)
from mtac.domain.research_workflow import (Outcome, OutcomeKind, Step, StepKind, check_budget, check_close,
                                           usage, verification_support)
from mtac.domain.untrusted import ProtectedValue, check_outbound
from mtac.ports.messages import ContractError, RecordedRefusal


@dataclass(frozen=True)
class ResearchSettings:
    """Trusted per-project research settings (configuration, never a request)."""
    rules: SourceRules = SourceRules()
    policy: FetchPolicy = None               # None: fetching is not configured for the project
    protected: tuple = ()                    # ProtectedValue: never in a question or an outbound URL

    def __post_init__(self):
        if not isinstance(self.rules, SourceRules) or (self.policy is not None and
                                                       not isinstance(self.policy, FetchPolicy)):
            raise ContractError('invalid_research_settings', 'settings')
        if not isinstance(self.protected, tuple) or not all(isinstance(p, ProtectedValue) for p in self.protected):
            raise ContractError('invalid_protected_values', 'settings.protected')


def _contract(fn):
    def wrapped(*a, **kw):
        try:
            return fn(*a, **kw)
        except ContractError:
            raise
        except DomainError as exc:
            raise ContractError(exc.reason, exc.subject) from None
    wrapped.__name__, wrapped.__doc__ = fn.__name__, fn.__doc__
    return wrapped


class ResearchWorkflow:
    def __init__(self, research, workflow, clock, *, fetcher=None, settings=None):
        """`settings(project_id)` returns the project's `ResearchSettings` (default: no rules, no fetching)."""
        self._research, self._workflow, self._clock, self._fetcher = research, workflow, clock, fetcher
        self._settings = settings or (lambda project_id: ResearchSettings())

    @property
    def can_fetch(self):
        return self._fetcher is not None

    # --- question ----------------------------------------------------------------------------------------------------
    @_contract
    def open_question(self, actor, project_id, question_id, *, gap, question, budget, requirement_ids=(), tx):
        actor = self._trusted(actor)
        if not isinstance(budget, ResearchBudget):
            raise ContractError('budget_required', 'budget')
        protected = self._config(project_id).protected
        for text, channel in ((question, 'question'), (gap, 'gap')):
            check_outbound(text, protected, channel=channel, max_len=4000)
        q = ResearchQuestion(project_id, question_id, gap, question, budget, self._clock(), tuple(requirement_ids))
        self._research.add_question(q, tx=tx)
        self._step(tx, actor, q, (), StepKind.OPENED, question_id)
        return q

    # --- sources -----------------------------------------------------------------------------------------------------
    @_contract
    def import_document(self, actor, project_id, question_id, source_id, *, document_ref, content, declared_class=None,
                        declared_ref=None, license='UNKNOWN', version=None, tx):
        """The owner imports a document. Its class is E unless the owner declares one with a reference."""
        actor = self._trusted(actor)
        q, steps = self._open(tx, project_id, question_id)
        self._budget(tx, actor, q, steps, acquiring=True)
        now = self._clock()
        source = register_source(project_id=project_id, source_id=source_id, question_id=question_id,
                                 origin=Origin.IMPORTED, locator='doc:' + check_ref(document_ref, 'document_ref'),
                                 retrieved_at=now, content=content, rules=self._config(project_id).rules, now=now,
                                 declared_class=declared_class, declared_ref=declared_ref, declared_by=actor,
                                 license=license, version=version)
        self._research.add_source(source, content, tx=tx)
        self._step(tx, actor, q, steps, StepKind.SOURCE, source_id)
        return source

    @_contract
    def fetch(self, actor, project_id, question_id, source_id, *, url, license='UNKNOWN', version=None, tx):
        """Fetch through the trusted fetcher (offline replay). A refused URL is recorded and counts as an iteration."""
        actor = self._trusted(actor)
        cfg = self._config(project_id)
        if self._fetcher is None or cfg.policy is None:
            raise ContractError('fetch_not_configured', 'research.fetch')
        q, steps = self._open(tx, project_id, question_id)
        self._budget(tx, actor, q, steps, acquiring=True)
        try:
            source, prov = self._fetcher.fetch(project_id=project_id, question_id=question_id, source_id=source_id,
                                               url=url, policy=cfg.policy, rules=cfg.rules, protected=cfg.protected,
                                               license=license, version=version, tx=tx)
        except RecordedRefusal:
            self._step(tx, actor, q, steps, StepKind.DENIED, source_id)
            raise
        self._step(tx, actor, q, steps, StepKind.SOURCE, source_id)
        return source, prov

    # --- findings ----------------------------------------------------------------------------------------------------
    @_contract
    def add_finding(self, actor, project_id, question_id, finding_id, *, claim, kind, spans=(), based_on=(),
                    limits=None, applicability=None, tx):
        """`spans`: (source_id, start, end) byte offsets; the trusted side hashes the cited bytes."""
        actor = self._trusted(actor)
        q, steps = self._open(tx, project_id, question_id)
        self._budget(tx, actor, q, steps, acquiring=False)
        if not isinstance(kind, FindingKind):
            raise ContractError('invalid_kind', 'finding.kind')
        built = []
        for item in spans:
            source_id, start, end = item
            content = self._research.content(project_id, source_id, tx=tx)
            if not (type(start) is int and type(end) is int) or not 0 <= start < end <= len(content):
                raise ContractError('invalid_span', 'finding.spans')
            built.append(span_of(source_id, content, start, end))
        for fid in based_on:
            prior = self._research.finding(project_id, fid, tx=tx)
            if prior is None or prior.question_id != question_id:
                raise ContractError('finding_of_another_question', 'finding.based_on')
        finding = Finding(project_id, finding_id, question_id, claim, kind, tuple(built), tuple(based_on), limits,
                          applicability)
        support = self._research.add_finding(finding, tx=tx)
        self._step(tx, actor, q, steps, StepKind.FINDING, finding_id)
        return finding, support

    # --- knowledge ---------------------------------------------------------------------------------------------------
    @_contract
    def propose_knowledge(self, actor, project_id, question_id, record_id, *, statement, finding_ids, valid_until,
                          applies_to=(), tx):
        actor = self._trusted(actor)
        q, steps = self._open(tx, project_id, question_id)
        self._budget(tx, actor, q, steps, acquiring=False)
        own = set(self._workflow.question_findings(project_id, question_id, tx=tx))
        if not finding_ids or any(f not in own for f in finding_ids):
            raise ContractError('finding_of_another_question', 'knowledge.finding_ids')
        record = KnowledgeRecord(project_id, record_id, statement, tuple(finding_ids), valid_until, tuple(applies_to))
        if record.valid_until <= self._clock():
            raise ContractError('expiry_in_past', 'knowledge.valid_until')
        self._research.put_knowledge(record, actor_id=actor.id, recorded_at=self._clock(), tx=tx)
        self._workflow.link_knowledge(project_id, record_id, question_id, tx=tx)
        self._step(tx, actor, q, steps, StepKind.KNOWLEDGE, record_id)
        return record

    @_contract
    def review(self, actor, project_id, record_id, *, review_ref, tx):
        actor = self._trusted(actor)
        return self._transition(tx, actor, project_id, record_id, K.REVIEWED, ref=review_ref)

    @_contract
    def verify(self, actor, project_id, record_id, *, evidence_ref=None, observed_versions=None, tx):
        """VERIFIED with a `verification:<id>` reference, or by the support of every finding of the record: each
        A or B, none citing flagged content."""
        actor = self._trusted(actor)
        if evidence_ref is not None and actor.kind is not ActorKind.OWNER:
            raise ContractError('verification_ref_requires_owner', 'evidence_ref')   # not resolvable in P04
        rec = self._record(tx, project_id, record_id)
        support = None
        if evidence_ref is None:
            supports = [self._research.finding_support(project_id, f, tx=tx) for f in rec.finding_ids]
            flagged = any(self._research.finding_flags(project_id, f, tx=tx) for f in rec.finding_ids)
            support = verification_support(supports, flagged)
        return self._transition(tx, actor, project_id, record_id, K.VERIFIED, evidence_ref=evidence_ref,
                                support=support, observed_versions=observed_versions)

    @_contract
    def approve(self, actor, project_id, record_id, *, approval_ref, observed_versions=None, tx):
        """The owner approves knowledge (bound to its version and content hash)."""
        actor = self._trusted(actor)
        return self._transition(tx, actor, project_id, record_id, K.APPROVED, ref=approval_ref,
                                observed_versions=observed_versions)

    @_contract
    def deprecate(self, actor, project_id, record_id, *, ref, tx):
        actor = self._trusted(actor)
        return self._transition(tx, actor, project_id, record_id, K.DEPRECATED, ref=ref)

    @_contract
    def revalidate(self, actor, project_id, record_id, *, valid_until, applies_to=None, tx):
        """Stale or changed knowledge (ADV-08): a new version back in DISCOVERED, approval removed."""
        actor = self._trusted(actor)
        rec = self._record(tx, project_id, record_id)
        new, _ = revalidate(rec, actor=actor, expected_revision=rec.revision, now=self._clock(),
                            valid_until=valid_until, applies_to=applies_to)
        self._research.put_knowledge(new, actor_id=actor.id, recorded_at=self._clock(), tx=tx)
        return new

    # --- outcome -----------------------------------------------------------------------------------------------------
    @_contract
    def close(self, actor, project_id, question_id, *, kind, summary, record_id=None, finding_ids=(),
              observed_versions=None, tx):
        actor = self._trusted(actor)
        q, _ = self._open(tx, project_id, question_id)
        outcome = Outcome(project_id, question_id, kind, summary, actor.kind, actor.id, self._clock(), record_id,
                          tuple(finding_ids))
        record = linked = None
        if record_id is not None:
            record = self._research.knowledge(project_id, record_id, tx=tx)
            linked = self._workflow.knowledge_question(project_id, record_id, tx=tx)
        check_close(outcome, q, set(self._workflow.question_findings(project_id, question_id, tx=tx)), record,
                    linked, self._clock(), observed_versions or {})
        return self._workflow.close(outcome, tx=tx)

    # --- reads -------------------------------------------------------------------------------------------------------
    @_contract
    def status(self, project_id, question_id, *, tx):
        """The question with its usage, assessment (sources), comparison (findings), knowledge and outcome."""
        q = self._research.question(project_id, question_id, tx=tx)
        if q is None:
            raise ContractError('unknown_question', 'question_id')
        now = self._clock()
        steps = self._workflow.steps(project_id, question_id, tx=tx)
        u = usage(q, steps, now)
        sources = []
        for sid in self._workflow.question_sources(project_id, question_id, tx=tx):
            s = self._research.source(project_id, sid, tx=tx)
            sources.append({'source_id': s.id, 'class': s.source_class.value, 'origin': s.origin.value,
                            'locator': s.final_locator, 'license': s.license, 'version': s.version,
                            'fetched': self._research.fetch_provenance(project_id, sid, tx=tx) is not None,
                            'flags': sorted({f.kind.value for f in self._research.flags(project_id, sid, tx=tx)})})
        findings = []
        for fid in self._workflow.question_findings(project_id, question_id, tx=tx):
            f = self._research.finding(project_id, fid, tx=tx)
            support = self._research.finding_support(project_id, fid, tx=tx)
            findings.append({'finding_id': f.id, 'kind': f.kind.value, 'claim': f.claim,
                             'support': support.value if support else None,
                             'sources': sorted({s.source_id for s in f.spans}), 'based_on': list(f.based_on),
                             'flags': sorted({x.kind.value for x in self._research.finding_flags(project_id, fid,
                                                                                               tx=tx)})})
        knowledge = []
        for rid in self._workflow.question_knowledge(project_id, question_id, tx=tx):
            rec = self._research.knowledge(project_id, rid, tx=tx)
            knowledge.append({'record_id': rec.id, 'state': rec.state.value, 'version': rec.version,
                              'revision': rec.revision, 'statement': rec.statement,
                              'valid_until': rec.valid_until.isoformat(),
                              'expired': freshness(rec, now, {}).value == 'EXPIRED',
                              'applies_to': [list(a) for a in rec.applies_to]})
        out = self._workflow.outcome(project_id, question_id, tx=tx)
        b = q.budget
        return {'question_id': q.id, 'gap': q.gap, 'question': q.question,
                'state': 'CLOSED' if out else 'OPEN',
                'budget': {'max_iterations': b.max_iterations, 'max_seconds': b.max_seconds,
                           'max_sources': b.max_sources},
                'usage': {'iterations': u.iterations, 'sources': u.sources,
                          'elapsed_seconds': int(u.elapsed_seconds)},
                'steps': len(steps), 'denials': len(self._research.denials(project_id, question_id, tx=tx)),
                'sources': sources, 'findings': findings, 'knowledge': knowledge,
                'outcome': None if out is None else {'kind': out.kind.value, 'summary': out.summary,
                                                     'record_id': out.record_id,
                                                     'finding_ids': list(out.finding_ids),
                                                     'closed_at': out.closed_at.isoformat()}}

    @_contract
    def search(self, project_id, text, *, limit=20, tx):
        """References (kind, id, revision) in this project; whether a hit is trusted is decided on the record."""
        return self._research.search(project_id, text, limit=limit, tx=tx)

    def knowledge_trusted(self, project_id, record_id, observed_versions, *, tx):
        rec = self._research.knowledge(project_id, record_id, tx=tx)
        return rec is not None and trusted_now(rec, self._clock(), observed_versions)

    # --- helpers -----------------------------------------------------------------------------------------------------
    @staticmethod
    def _trusted(actor):
        if not isinstance(actor, Actor) or actor.kind not in (ActorKind.OWNER, ActorKind.SYSTEM):
            raise ContractError('trusted_role_required', 'actor')
        return actor

    def _config(self, project_id):
        cfg = self._settings(project_id)
        if not isinstance(cfg, ResearchSettings):
            raise ContractError('invalid_research_settings', 'settings')
        return cfg

    def _open(self, tx, project_id, question_id):
        q = self._research.question(project_id, question_id, tx=tx)
        if q is None:
            raise ContractError('unknown_question', 'question_id')
        if self._workflow.outcome(project_id, question_id, tx=tx) is not None:
            raise ContractError('question_closed', 'question_id')
        return q, self._workflow.steps(project_id, question_id, tx=tx)

    def _budget(self, tx, actor, q, steps, *, acquiring):
        """Refuse a step past the budget; the question is closed as a BLOCKER first, and that is kept."""
        try:
            return check_budget(q, steps, self._clock(), acquiring=acquiring)
        except DomainError as exc:
            self._workflow.close(Outcome(q.project_id, q.id, OutcomeKind.BLOCKER,
                                         'Research budget exhausted: %s.' % exc.subject, actor.kind, actor.id,
                                         self._clock()), tx=tx)
            raise RecordedRefusal(exc.reason, exc.subject) from None

    def _step(self, tx, actor, q, steps, kind, ref):
        self._workflow.add_step(Step(q.project_id, q.id, len(steps) + 1, kind, ref, actor.kind, actor.id,
                                     self._clock()), tx=tx)

    def _record(self, tx, project_id, record_id):
        rec = self._research.knowledge(project_id, record_id, tx=tx)
        if rec is None:
            raise ContractError('unknown_knowledge', 'record_id')
        return rec

    def _transition(self, tx, actor, project_id, record_id, to, **kw):
        rec = self._record(tx, project_id, record_id)
        new, _ = transition(rec, to, actor=actor, expected_revision=rec.revision, now=self._clock(), **kw)
        self._research.put_knowledge(new, actor_id=actor.id, recorded_at=self._clock(), tx=tx)
        return new
