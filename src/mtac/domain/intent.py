"""INT-02 intent model: facts kept apart from hypotheses (blueprint §5 DIM-01..12, DOC-006).

- EXPLICIT items restate what a source says and must cite it;
- INFERRED items are hypotheses: they cite evidence spans and must carry rationale, at least one
  alternative interpretation and a stated uncertainty;
- ASSUMED items need rationale and a delegation reference (assumptions permit isolated research only).
There is deliberately no numeric confidence field: model self-confidence is not evidence (§5).
"""
import re
from dataclasses import dataclass
from enum import Enum

from mtac.domain.brief import SourceSpan, coverage
from mtac.domain.common import DomainError, canonical_hash, check_id, check_ref, check_same_project, check_text


class Dimension(Enum):
    EXPLICIT_NEEDS = 'DIM-01'
    IMPLICIT_NEEDS = 'DIM-02'
    INTENT = 'DIM-03'
    INSIGHTS = 'DIM-04'
    BUSINESS_OBJECTIVES = 'DIM-05'
    STAKEHOLDERS = 'DIM-06'
    JOURNEY = 'DIM-07'
    EXISTING_SYSTEMS = 'DIM-08'
    CONSTRAINTS = 'DIM-09'
    RISKS = 'DIM-10'
    SUCCESS_CRITERIA = 'DIM-11'
    FUTURE_DIRECTION = 'DIM-12'


class IntentKind(Enum):
    EXPLICIT = 'EXPLICIT'
    INFERRED = 'INFERRED'
    ASSUMED = 'ASSUMED'


class Uncertainty(Enum):         # a categorical statement of what is unknown, not a model score
    LOW = 'LOW'
    MEDIUM = 'MEDIUM'
    HIGH = 'HIGH'


_FACET_KEY = re.compile(r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$')


@dataclass(frozen=True)
class IntentItem:
    project_id: str
    id: str
    dimension: Dimension
    kind: IntentKind
    statement: str
    spans: tuple = ()
    rationale: str = ''
    alternatives: tuple = ()
    uncertainty: Uncertainty = None
    delegation_ref: str = None
    facets: tuple = ()               # (key, value) pairs used by the conflict detector, e.g. ('platform', 'windows')

    def __post_init__(self):
        check_id(self.project_id, 'intent.project_id')
        check_id(self.id, 'intent.id')
        if not isinstance(self.dimension, Dimension):
            raise DomainError('invalid_dimension', 'intent.dimension')
        if not isinstance(self.kind, IntentKind):
            raise DomainError('invalid_kind', 'intent.kind')
        check_text(self.statement, 'intent.statement', 4000)
        if not isinstance(self.spans, tuple) or not all(isinstance(s, SourceSpan) for s in self.spans):
            raise DomainError('invalid_spans', 'intent.spans')
        if not isinstance(self.alternatives, tuple):
            raise DomainError('invalid_alternatives', 'intent.alternatives')
        for a in self.alternatives:
            check_text(a, 'intent.alternatives', 2000)
        if not isinstance(self.facets, tuple):
            raise DomainError('invalid_facets', 'intent.facets')
        for pair in self.facets:
            if not (isinstance(pair, tuple) and len(pair) == 2 and isinstance(pair[0], str)
                    and _FACET_KEY.match(pair[0]) and isinstance(pair[1], str) and pair[1]):
                raise DomainError('invalid_facet', 'intent.facets')
        if len({k for k, _ in self.facets}) != len(self.facets):
            raise DomainError('duplicate_facet_key', 'intent.facets')
        if self.kind is IntentKind.EXPLICIT:
            if not self.spans:
                raise DomainError('explicit_needs_source_span', 'intent.spans')
        elif self.kind is IntentKind.INFERRED:
            if not self.spans:
                raise DomainError('inference_needs_evidence_span', 'intent.spans')
            check_text(self.rationale, 'intent.rationale', 4000)
            if not self.alternatives:
                raise DomainError('inference_needs_alternative', 'intent.alternatives')
            if not isinstance(self.uncertainty, Uncertainty):
                raise DomainError('inference_needs_uncertainty', 'intent.uncertainty')
        else:
            check_text(self.rationale, 'intent.rationale', 4000)
            check_ref(self.delegation_ref, 'intent.delegation_ref')

    @property
    def is_fact(self):
        return self.kind is IntentKind.EXPLICIT


@dataclass(frozen=True)
class IntentModel:
    brief: object                    # mtac.domain.brief.Brief
    items: tuple = ()

    @property
    def project_id(self):
        return self.brief.project_id

    def add(self, item):
        if not isinstance(item, IntentItem):
            raise DomainError('invalid_intent_item')
        check_same_project(item.project_id, self.project_id, 'intent')
        if any(i.id == item.id for i in self.items):
            raise DomainError('duplicate_intent_item', 'intent.id')
        for span in item.spans:
            self.brief.span_text(span)                     # cited text must exist in a recorded source
        return IntentModel(self.brief, self.items + (item,))

    def item(self, item_id):
        for i in self.items:
            if i.id == item_id:
                return i
        raise DomainError('unknown_intent_item', 'intent.id')

    def facts(self):
        return tuple(i for i in self.items if i.kind is IntentKind.EXPLICIT)

    def hypotheses(self):
        return tuple(i for i in self.items if i.kind is not IntentKind.EXPLICIT)

    def coverage(self):
        return coverage(self.brief, [s for i in self.items for s in i.spans])

    @property
    def content_hash(self):
        """Canonical hash of this exact model: the brief's sources (by content hash) and every item field. A record
        derived from the model (a BRD, WP-P05-01) names this hash, so a changed model is detected."""
        return canonical_hash({
            'project_id': self.project_id,
            'sources': sorted([s.id, s.content_hash] for s in self.brief.sources),
            'items': sorted([[i.id, i.dimension.value, i.kind.value, i.statement,
                              [[s.source_id, s.start, s.end] for s in i.spans], i.rationale, list(i.alternatives),
                              None if i.uncertainty is None else i.uncertainty.value, i.delegation_ref,
                              [list(f) for f in i.facets]] for i in self.items])})


@dataclass(frozen=True)
class RubricExpectation:
    """One predeclared, human-labelled expectation for a seeded brief (INT-T02)."""
    id: str
    dimension: Dimension
    kind: IntentKind
    must_cite: str                   # text the matching item's spans must include
    min_alternatives: int = 0


@dataclass(frozen=True)
class RubricResult:
    matched: tuple                   # (expectation id, intent item id)
    missed: tuple                    # expectation ids
    unexpected: tuple                # intent item ids no expectation matched: for human review, not failures
    note: str = 'automated pre-check against a predeclared rubric; the human rubric review is separate'

    @property
    def all_matched(self):
        return not self.missed


def evaluate_rubric(model, expectations):
    matched, missed, used = [], [], set()
    for exp in expectations:
        hit = None
        for item in model.items:
            if item.dimension is exp.dimension and item.kind is exp.kind and \
                    len(item.alternatives) >= exp.min_alternatives and \
                    any(exp.must_cite in model.brief.span_text(s) for s in item.spans):
                hit = item
                break
        if hit is None:
            missed.append(exp.id)
        else:
            matched.append((exp.id, hit.id))
            used.add(hit.id)
    unexpected = tuple(i.id for i in model.items if i.id not in used)
    return RubricResult(tuple(matched), tuple(missed), unexpected)


def model_canonical(model):
    """The full intent model as plain data: every source (text, provenance, time) and every item. Stored as a
    content-addressed snapshot (WP-P05-02); `model_from_canonical` rebuilds it and the store re-checks its hash."""
    return {
        'project_id': model.project_id,
        'sources': [[s.id, s.kind.value, s.title, s.text, s.provenance, s.received_at.isoformat(), s.binary_sha256]
                    for s in model.brief.sources],
        'items': [[i.id, i.dimension.value, i.kind.value, i.statement, [[s.source_id, s.start, s.end] for s in i.spans],
                   i.rationale, list(i.alternatives), None if i.uncertainty is None else i.uncertainty.value,
                   i.delegation_ref, [list(f) for f in i.facets]] for i in model.items]}


def model_from_canonical(data):
    from datetime import datetime
    from mtac.domain.brief import Brief, BriefSource, SourceKind
    try:
        project = data['project_id']
        brief = Brief(project)
        for sid, kind, title, text, prov, at, binary in data['sources']:
            brief = brief.add(BriefSource(project, sid, SourceKind(kind), title, text, prov,
                                          datetime.fromisoformat(at), binary))
        model = IntentModel(brief)
        for iid, dim, kind, stmt, spans, why, alts, unc, deleg, facets in data['items']:
            model = model.add(IntentItem(
                project, iid, Dimension(dim), IntentKind(kind), stmt, tuple(SourceSpan(*s) for s in spans), why,
                tuple(alts), None if unc is None else Uncertainty(unc), deleg, tuple(tuple(f) for f in facets)))
        return model
    except DomainError:
        raise                                   # the record's own refusal, as it gave it
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DomainError('malformed_intent_model', 'intent') from None
