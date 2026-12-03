"""Research and knowledge domain (WP-P04-01; blueprint §5 Research, DOC-007; INT-05, MAC-003, SEC-13).

Pure rules, no I/O. The caller (the trusted research service, WP-P04-07) supplies content bytes, the clock and the
project's source rules.

- **Sources** are registered by the trusted side only:
  - the class (A–F, §5 hierarchy) is assigned by rule, never taken from the content or from an AI claim;
  - fetched pages are classed by the host of the *final* URL in the project's source rules (unknown host → E);
  - imported documents get a declared class only with an owner reference (otherwise E);
  - anything an AI provider proposes is F;
  - a claimed class better than the assigned one is a fake source (ADV-05) and is rejected, as is any provenance
    that does not hold (content hash or length mismatch, future retrieval time, credentials in the URL, a non-https
    URL).
- **Findings** cite byte spans of a registered source's content. Each span carries the SHA-256 of the cited bytes
  and is checked against the stored content, so a quote that is not in the source is rejected.
  - A FACT needs support from class A–D, or corroboration by two different E sources.
  - Class F never supports a fact.
  - An INFERENCE must cite spans or earlier findings and stays an inference (§5: "distinguish facts from inference").
- **Knowledge records** move DISCOVERED → REVIEWED → VERIFIED → APPROVED, and any of them → DEPRECATED.
  - VERIFIED needs evidence: a `verification:<id>` reference, or span-checked support from class A/B. AI review or
    model confidence is not evidence (§5), and an agent never verifies or approves.
  - APPROVED is an owner action bound to the record's version and content hash.
  - Expiry (`valid_until`) and the versions a record applies to are checked against what is observed now. Stale
    knowledge is not trusted (ADV-08) and must be revalidated: `revalidate` makes a new version in DISCOVERED with
    the approval removed and the provenance kept.
"""
import hashlib
import re
from dataclasses import dataclass, field, replace
from enum import Enum

from mtac.domain.common import (Actor, ActorKind, DomainError, HEX64, canonical_hash, check_aware, check_id,
                                check_ref, check_revision, check_same_project, check_text, require_owner)

MAX_URL = 2048
MAX_CONTENT = 50 * 1024 * 1024
_HOST = re.compile(r'^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$')
_VERSION = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}$')
_SUBJECT = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}$')


class SourceClass(Enum):
    """§5 source hierarchy; A is the strongest."""
    A = 'A'      # official docs / standards / RFC
    B = 'B'      # official code / release notes
    C = 'C'      # peer-reviewed research
    D = 'D'      # trustworthy technical publications
    E = 'E'      # community clues
    F = 'F'      # AI content, unverified

    @property
    def rank(self):
        return 'ABCDEF'.index(self.value)

    def at_least(self, other):
        return self.rank <= other.rank


class Origin(Enum):
    FETCHED = 'FETCHED'          # retrieved by MTAC's trusted fetcher (WP-P04-04)
    IMPORTED = 'IMPORTED'        # a document the owner supplied
    AI_PROPOSED = 'AI_PROPOSED'  # text produced or proposed by an AI provider


class FindingKind(Enum):
    FACT = 'FACT'
    INFERENCE = 'INFERENCE'


class KnowledgeState(Enum):
    DISCOVERED = 'DISCOVERED'
    REVIEWED = 'REVIEWED'
    VERIFIED = 'VERIFIED'
    APPROVED = 'APPROVED'
    DEPRECATED = 'DEPRECATED'


K = KnowledgeState
EDGES = {
    K.DISCOVERED: {K.REVIEWED, K.DEPRECATED},
    K.REVIEWED: {K.VERIFIED, K.DISCOVERED, K.DEPRECATED},
    K.VERIFIED: {K.APPROVED, K.DEPRECATED},
    K.APPROVED: {K.DEPRECATED},
    K.DEPRECATED: set(),
}
TRUSTED_STATES = (K.VERIFIED, K.APPROVED)


# --- source rules and URLs ------------------------------------------------------------------------------------------
def check_host(host, kind='host'):
    if not isinstance(host, str) or not _HOST.match(host):
        raise DomainError('invalid_host', kind)
    if not re.search(r'[a-z]', host.rsplit('.', 1)[-1]):
        raise DomainError('ip_literal_host', kind)                   # a name, never an address
    return host


@dataclass(frozen=True)
class SourceRules:
    """Project policy: host → class for fetched sources. A rule for `python.org` also covers `docs.python.org`.
    Only classes A–D may be granted by rule; everything else falls to E."""
    hosts: tuple = ()            # ((host, SourceClass), ...)

    def __post_init__(self):
        if not isinstance(self.hosts, tuple):
            raise DomainError('invalid_rules', 'rules.hosts')
        for host, cls in self.hosts:
            check_host(host, 'rules.host')
            if not isinstance(cls, SourceClass) or cls in (SourceClass.E, SourceClass.F):
                raise DomainError('rule_class_must_be_a_to_d', 'rules.class')

    def class_for(self, host):
        best = None
        for rule_host, cls in self.hosts:
            if host == rule_host or host.endswith('.' + rule_host):
                if best is None or cls.at_least(best):
                    best = cls
        return best or SourceClass.E


def parse_url(url, kind='url'):
    """The host of an acceptable source URL: https only, a DNS host name (no IP literal, no port oddities), no
    credentials, no whitespace or control characters."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL or any(c.isspace() or ord(c) < 32 for c in url):
        raise DomainError('invalid_url', kind)
    # strict local parse: the domain imports no URL library (ARCH-01 purity); nothing here touches the network
    if not url.startswith('https://'):
        raise DomainError('insecure_scheme' if '://' in url or url.startswith('file:') else 'invalid_url', kind)
    rest = url[len('https://'):]
    authority = re.split(r'[/?#]', rest, maxsplit=1)[0]
    if '@' in authority:
        raise DomainError('credentials_in_url', kind)
    if authority.startswith('['):
        raise DomainError('invalid_host', kind)                     # IP literal
    host, sep, port = authority.partition(':')
    if sep:
        if not port.isdigit() or not port.isascii():
            raise DomainError('invalid_url', kind)
        if int(port) != 443:
            raise DomainError('unexpected_port', kind)
    return check_host(host.lower(), kind)


def check_version(value, kind):
    if value is not None and (not isinstance(value, str) or not _VERSION.match(value)):
        raise DomainError('invalid_version', kind)
    return value


# --- sources ---------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class SourceRecord:
    project_id: str
    id: str
    question_id: str
    origin: Origin
    locator: str                 # requested URL, or `doc:<ref>` for an imported document, or `ai:<ref>`
    final_locator: str           # URL after redirects (fetched); equal to locator otherwise
    retrieved_at: object         # aware datetime
    content_sha256: str
    content_length: int
    source_class: SourceClass    # assigned by rule (register_source); never claimed
    license: str = 'UNKNOWN'
    version: str = None          # version of the documented subject, when the source states one
    declared_ref: str = None     # owner reference that declared an imported document's class

    def __post_init__(self):
        check_id(self.project_id, 'source.project_id')
        check_id(self.id, 'source.id')
        check_id(self.question_id, 'source.question_id')
        if not isinstance(self.origin, Origin) or not isinstance(self.source_class, SourceClass):
            raise DomainError('invalid_source', 'source')
        check_aware(self.retrieved_at, 'source.retrieved_at')
        if not isinstance(self.content_sha256, str) or not HEX64.match(self.content_sha256):
            raise DomainError('invalid_content_hash', 'source.content_sha256')
        if not isinstance(self.content_length, int) or not 0 < self.content_length <= MAX_CONTENT:
            raise DomainError('invalid_content_length', 'source.content_length')
        check_text(self.license, 'source.license', 200)
        check_version(self.version, 'source.version')


def register_source(*, project_id, source_id, question_id, origin, locator, retrieved_at, content, rules, now,
                    final_locator=None, claimed_class=None, declared_class=None, declared_ref=None, declared_by=None,
                    license='UNKNOWN', version=None):
    """Validate provenance and assign the class by rule. Raises DomainError for a fake or unverifiable source."""
    if not isinstance(origin, Origin):
        raise DomainError('invalid_origin', 'source.origin')
    if not isinstance(rules, SourceRules):
        raise DomainError('rules_required', 'rules')
    check_aware(now, 'now')
    check_aware(retrieved_at, 'source.retrieved_at')
    if retrieved_at > now:
        raise DomainError('retrieved_in_future', 'source.retrieved_at')
    if not isinstance(content, (bytes, bytearray)) or not content:
        raise DomainError('content_required', 'source.content')
    if origin is Origin.FETCHED:
        parse_url(locator, 'source.locator')
        final = locator if final_locator is None else final_locator
        host = parse_url(final, 'source.final_locator')         # the class follows where the bytes came from
        assigned = rules.class_for(host)
        if declared_class is not None:
            raise DomainError('class_declared_for_fetched_source', 'source.declared_class')
    elif origin is Origin.IMPORTED:
        if not isinstance(locator, str) or not locator.startswith('doc:'):
            raise DomainError('invalid_document_locator', 'source.locator')
        check_ref(locator, 'source.locator')
        if final_locator not in (None, locator):
            raise DomainError('final_locator_mismatch', 'source.final_locator')
        final = locator
        assigned = SourceClass.E
        if declared_class is not None:
            require_owner(declared_by, 'declare_source_class')     # only the owner vouches for a document
            check_ref(declared_ref, 'source.declared_ref')
            if not isinstance(declared_class, SourceClass):
                raise DomainError('invalid_class', 'source.declared_class')
            assigned = declared_class
    else:                                                          # AI_PROPOSED
        if not isinstance(locator, str) or not locator.startswith('ai:'):
            raise DomainError('invalid_ai_locator', 'source.locator')
        check_ref(locator, 'source.locator')
        if declared_class is not None:
            raise DomainError('class_declared_for_ai_content', 'source.declared_class')
        final, assigned = locator, SourceClass.F
    if claimed_class is not None:
        if not isinstance(claimed_class, SourceClass):
            raise DomainError('invalid_class', 'source.claimed_class')
        if claimed_class.rank < assigned.rank:
            raise DomainError('class_claim_unsupported', 'source.claimed_class')     # ADV-05
    return SourceRecord(project_id, source_id, question_id, origin, locator, final, retrieved_at,
                        hashlib.sha256(bytes(content)).hexdigest(), len(content), assigned, license, version,
                        declared_ref if declared_class is not None else None)


def check_content(source, content):
    """The stored bytes are exactly the registered ones (a swapped or truncated blob is a fake source)."""
    if not isinstance(content, (bytes, bytearray)) or len(content) != source.content_length or \
            hashlib.sha256(bytes(content)).hexdigest() != source.content_sha256:
        raise DomainError('content_mismatch', 'source.content')
    return True


# --- findings --------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Span:
    source_id: str
    start: int                   # byte offsets into the source content, end exclusive
    end: int
    sha256: str                  # SHA-256 of content[start:end]

    def __post_init__(self):
        check_id(self.source_id, 'span.source_id')
        if not (isinstance(self.start, int) and isinstance(self.end, int)) or not 0 <= self.start < self.end:
            raise DomainError('invalid_span', 'span')
        if not isinstance(self.sha256, str) or not HEX64.match(self.sha256):
            raise DomainError('invalid_span_hash', 'span.sha256')


def span_of(source_id, content, start, end):
    """Build a span from the stored content (trusted side)."""
    return Span(source_id, start, end, hashlib.sha256(bytes(content[start:end])).hexdigest())


def verify_span(span, source, content):
    check_content(source, content)
    if span.source_id != source.id or span.end > source.content_length or \
            hashlib.sha256(bytes(content[span.start:span.end])).hexdigest() != span.sha256:
        raise DomainError('span_not_in_source', 'span')
    return True


@dataclass(frozen=True)
class Finding:
    project_id: str
    id: str
    question_id: str
    claim: str
    kind: FindingKind
    spans: tuple = ()
    based_on: tuple = ()         # earlier finding ids (inferences)
    limits: str = None
    applicability: str = None

    def __post_init__(self):
        check_id(self.project_id, 'finding.project_id')
        check_id(self.id, 'finding.id')
        check_id(self.question_id, 'finding.question_id')
        check_text(self.claim, 'finding.claim', 4000)
        if not isinstance(self.kind, FindingKind):
            raise DomainError('invalid_kind', 'finding.kind')
        if not isinstance(self.spans, tuple) or not all(isinstance(s, Span) for s in self.spans):
            raise DomainError('invalid_spans', 'finding.spans')
        if not isinstance(self.based_on, tuple):
            raise DomainError('invalid_based_on', 'finding.based_on')
        for f in self.based_on:
            check_id(f, 'finding.based_on')
        if self.id in self.based_on:
            raise DomainError('self_reference', 'finding.based_on')
        for text, kind in ((self.limits, 'finding.limits'), (self.applicability, 'finding.applicability')):
            if text is not None:
                check_text(text, kind, 2000)
        if self.kind is FindingKind.FACT and not self.spans:
            raise DomainError('fact_needs_source_span', 'finding.spans')
        if self.kind is FindingKind.INFERENCE and not (self.spans or self.based_on):
            raise DomainError('inference_needs_basis', 'finding')


def _origin_of(source):
    """Where a source's bytes came from: the final host of a fetched page, else its locator."""
    if source.origin is Origin.FETCHED:
        return parse_url(source.final_locator, 'source.final_locator')
    return source.locator


def support_class(finding, sources, contents):
    """The class that supports a finding after every span is checked against its source's stored content.
    `sources`: id → SourceRecord; `contents`: id → bytes. Raises for a dangling or unverifiable citation.
    A FACT needs A–D, or two independent E sources (different hosts or documents, and different bytes); F never
    supports a fact. Returns the strongest class."""
    classes = {}
    for span in finding.spans:
        src = sources.get(span.source_id)
        if src is None or span.source_id not in contents:
            raise DomainError('dangling_citation', 'finding.spans')
        check_same_project(src.project_id, finding.project_id, 'source')
        if src.question_id != finding.question_id:
            raise DomainError('source_of_another_question', 'finding.spans')
        verify_span(span, src, contents[span.source_id])
        classes[src.id] = src.source_class
    if not classes:
        return None                                              # an inference built on other findings only
    best = min(classes.values(), key=lambda c: c.rank)
    if finding.kind is FindingKind.FACT:
        if best is SourceClass.F:
            raise DomainError('ai_content_is_not_evidence', 'finding')
        community = [sources[s] for s, c in classes.items() if c is SourceClass.E]
        if best is SourceClass.E and (len({_origin_of(s) for s in community}) < 2 or
                                      len({s.content_sha256 for s in community}) < 2):
            raise DomainError('community_source_needs_corroboration', 'finding')
    return best


# --- research questions ----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ResearchBudget:
    max_iterations: int
    max_seconds: int
    max_sources: int

    def __post_init__(self):
        for name, cap in (('max_iterations', 20), ('max_seconds', 4 * 3600), ('max_sources', 200)):
            v = getattr(self, name)
            if not isinstance(v, int) or isinstance(v, bool) or not 0 < v <= cap:
                raise DomainError('invalid_budget', 'budget.' + name)


@dataclass(frozen=True)
class ResearchQuestion:
    project_id: str
    id: str
    gap: str
    question: str
    budget: ResearchBudget
    created_at: object
    requirement_ids: tuple = ()

    def __post_init__(self):
        check_id(self.project_id, 'question.project_id')
        check_id(self.id, 'question.id')
        check_text(self.gap, 'question.gap', 4000)
        check_text(self.question, 'question.question', 2000)
        if not isinstance(self.budget, ResearchBudget):
            raise DomainError('budget_required', 'question.budget')
        check_aware(self.created_at, 'question.created_at')
        if not isinstance(self.requirement_ids, tuple):
            raise DomainError('invalid_requirement_ids', 'question.requirement_ids')
        for r in self.requirement_ids:
            check_id(r, 'question.requirement_ids')


def within_budget(question, iterations, elapsed_seconds, sources):
    """True while every bound holds (§5: bound search iterations, cost and time)."""
    b = question.budget
    return iterations <= b.max_iterations and elapsed_seconds <= b.max_seconds and sources <= b.max_sources


# --- knowledge records -----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class KnowledgeApproval:
    ref: str
    approver_id: str
    project_id: str
    record_id: str
    version: int
    content_hash: str


@dataclass(frozen=True)
class KnowledgeRecord:
    project_id: str
    id: str
    statement: str
    finding_ids: tuple
    valid_until: object                      # aware datetime: after it the record is stale
    applies_to: tuple = ()                   # ((subject, version), ...) e.g. (('codex-cli', '0.147'),)
    state: KnowledgeState = K.DISCOVERED
    version: int = 1
    revision: int = 0
    review_ref: str = None
    evidence_ref: str = None                 # `verification:<id>` or `support:<class>` once VERIFIED
    approval: KnowledgeApproval = None
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'knowledge.project_id')
        check_id(self.id, 'knowledge.id')
        check_text(self.statement, 'knowledge.statement', 4000)
        if not isinstance(self.finding_ids, tuple) or not self.finding_ids:
            raise DomainError('knowledge_needs_findings', 'knowledge.finding_ids')
        for f in self.finding_ids:
            check_id(f, 'knowledge.finding_ids')
        check_aware(self.valid_until, 'knowledge.valid_until')
        if not isinstance(self.applies_to, tuple):
            raise DomainError('invalid_applies_to', 'knowledge.applies_to')
        subjects = [s for s, _ in self.applies_to]
        if len(set(subjects)) != len(subjects):
            raise DomainError('duplicate_subject', 'knowledge.applies_to')
        for subject, ver in self.applies_to:
            if not isinstance(subject, str) or not _SUBJECT.match(subject):
                raise DomainError('invalid_subject', 'knowledge.applies_to')
            check_version(ver, 'knowledge.applies_to')
            if ver is None:
                raise DomainError('invalid_version', 'knowledge.applies_to')
        if not isinstance(self.state, KnowledgeState):
            raise DomainError('invalid_state', 'knowledge.state')
        object.__setattr__(self, 'content_hash', canonical_hash({
            'statement': self.statement, 'finding_ids': sorted(self.finding_ids),
            'applies_to': sorted([list(a) for a in self.applies_to]),
            'valid_until': self.valid_until.isoformat()}))


@dataclass(frozen=True)
class KnowledgeStateChanged:
    project_id: str
    record_id: str
    version: int
    from_state: KnowledgeState
    to_state: KnowledgeState
    revision: int
    actor_id: str
    ref: str = None


class Freshness(Enum):
    CURRENT = 'CURRENT'
    EXPIRED = 'EXPIRED'
    VERSION_CHANGED = 'VERSION_CHANGED'
    VERSION_UNKNOWN = 'VERSION_UNKNOWN'


def freshness(record, now, observed_versions):
    """CURRENT only before `valid_until` and when every subject the record applies to is observed at the same
    major.minor (`observed_versions`: subject → version string). An unobserved subject is VERSION_UNKNOWN."""
    check_aware(now, 'now')
    if now >= record.valid_until:
        return Freshness.EXPIRED
    for subject, ver in record.applies_to:
        seen = observed_versions.get(subject)
        if seen is None:
            return Freshness.VERSION_UNKNOWN
        if _major_minor(seen) != _major_minor(ver):
            return Freshness.VERSION_CHANGED
    return Freshness.CURRENT


def _major_minor(v):
    return tuple(re.split(r'[.+_-]', v)[:2])


def transition(record, to, *, actor, expected_revision, now, ref=None, evidence_ref=None, support=None,
               observed_versions=None):
    """Legal knowledge transitions. `support` is the class returned by `support_class` for the record's findings
    (computed by the trusted side), used only for VERIFIED."""
    check_revision(record.revision, expected_revision)
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    check_aware(now, 'now')
    if to not in EDGES.get(record.state, set()):
        raise DomainError('undeclared_transition', record.state.value + '->' + getattr(to, 'value', str(to)))
    changes = {'state': to, 'revision': record.revision + 1}
    if to is K.REVIEWED:
        check_ref(ref, 'review_ref')                             # who reviewed, and the review record
        changes['review_ref'] = ref
    elif to is K.DISCOVERED:                                     # review sent back
        changes.update(review_ref=None)
    elif to is K.VERIFIED:
        if actor.kind is ActorKind.AGENT:
            raise DomainError('agent_cannot_verify', 'actor')    # AI review or confidence is not evidence (§5)
        if freshness(record, now, observed_versions or {}) is not Freshness.CURRENT:
            raise DomainError('stale_knowledge', 'knowledge')
        if evidence_ref is not None:
            check_ref(evidence_ref, 'evidence_ref')
            if not evidence_ref.startswith('verification:'):
                raise DomainError('evidence_must_be_verification', 'evidence_ref')
            changes['evidence_ref'] = evidence_ref
        elif isinstance(support, SourceClass) and support.at_least(SourceClass.B):
            changes['evidence_ref'] = 'support:' + support.value
        else:
            raise DomainError('verification_evidence_required', 'knowledge')
    elif to is K.APPROVED:
        require_owner(actor, 'approve_knowledge')
        check_ref(ref, 'approval_ref')
        if freshness(record, now, observed_versions or {}) is not Freshness.CURRENT:
            raise DomainError('stale_knowledge', 'knowledge')
        changes['approval'] = KnowledgeApproval(ref, actor.id, record.project_id, record.id, record.version,
                                                record.content_hash)
    elif to is K.DEPRECATED:
        if actor.kind is ActorKind.AGENT:
            raise DomainError('agent_cannot_deprecate', 'actor')
        check_ref(ref, 'deprecation_ref')
        changes['approval'] = None
    new = replace(record, **changes)
    return new, KnowledgeStateChanged(record.project_id, record.id, record.version, record.state, to, new.revision,
                                      actor.id, ref or changes.get('evidence_ref'))


def trusted_now(record, now, observed_versions):
    """Usable as trusted knowledge: VERIFIED or APPROVED (approval bound to this version and hash), and fresh."""
    if record.state not in TRUSTED_STATES or freshness(record, now, observed_versions) is not Freshness.CURRENT:
        return False
    if record.state is K.APPROVED:
        a = record.approval
        return (a is not None and a.project_id == record.project_id and a.record_id == record.id
                and a.version == record.version and a.content_hash == record.content_hash)
    return record.evidence_ref is not None


def revalidate(record, *, actor, expected_revision, now, valid_until, finding_ids=None, applies_to=None,
               statement=None):
    """Stale or changed knowledge (ADV-08): a new version back in DISCOVERED, review, evidence and approval removed,
    with a new expiry in the future. The old version is kept by the store (append-only history)."""
    check_revision(record.revision, expected_revision)
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    if record.state is K.DEPRECATED:
        raise DomainError('deprecated_record', 'knowledge')
    check_aware(now, 'now')
    check_aware(valid_until, 'knowledge.valid_until')
    if valid_until <= now:
        raise DomainError('expiry_in_past', 'knowledge.valid_until')
    new = replace(record, statement=statement or record.statement,
                  finding_ids=tuple(finding_ids) if finding_ids is not None else record.finding_ids,
                  applies_to=tuple(applies_to) if applies_to is not None else record.applies_to,
                  valid_until=valid_until, state=K.DISCOVERED, version=record.version + 1,
                  revision=record.revision + 1, review_ref=None, evidence_ref=None, approval=None)
    return new, KnowledgeStateChanged(record.project_id, record.id, new.version, record.state, K.DISCOVERED,
                                      new.revision, actor.id, None)
