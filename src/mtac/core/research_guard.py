"""Research-zone guard (WP-P04-03; blueprint §5, §8 SEC-05 and data classes; RSH-02; ADV-06, ADV-07).

The trusted core builds every research request here and checks every research session's events. Nothing an
agent or a source writes reaches these choices.

- **Read-only request.** It permits no tools. The only capability it needs is text generation. The task text is
  the trusted preamble and question, then the sources as fenced data blocks (`mtac.domain.untrusted.frame`).
  The gateway still enforces the frozen provider, no paid spend, the deadline and stop on 401 or quota.
- **Data classes (§8).**
  - RESTRICTED is never sent: `ProviderRequest` refuses it, and RESTRICTED protected values are checked in every
    request.
  - CONFIDENTIAL needs an explicit authorization reference. Without one, CONFIDENTIAL protected values are
    checked as well.
  - The research question must also carry no credential, local path or e-mail address.
- **No action path from content.** A research session that reports a tool call or a file change is refused as a
  whole (`research_action_attempted`), and its output is not used. Accepted output is only a proposal: it can
  enter the record solely as an AI_PROPOSED source, which is class F and never evidence for a fact.
- **Denials are recorded.** Each refusal becomes an `OutboundDenial` that keeps the hash of the refused text,
  never the text itself.
"""
from mtac.domain.common import DataClass, DomainError, check_ref
from mtac.domain.research import Origin, register_source
from mtac.domain.untrusted import (Channel, ProtectedValue, check_outbound, check_outbound_query, check_outbound_url,
                                   data_block, denial_of, frame, MAX_REQUEST)
from mtac.ports.messages import ContractError
from mtac.ports.provider import Capability, ProviderEventType, ProviderRequest, ProviderStatus

RESEARCH_CAPABILITIES = (Capability.TEXT_GENERATION,)
RESEARCH_TOOLS = ()                                    # read-only: no tool, no workspace write
ACTION_EVENTS = (ProviderEventType.TOOL_CALL, ProviderEventType.FILE_CHANGE)


def _contract(fn):
    def wrapped(*a, **kw):
        try:
            return fn(*a, **kw)
        except DomainError as exc:
            raise ContractError(exc.reason, exc.subject) from None
    wrapped.__name__, wrapped.__doc__ = fn.__name__, fn.__doc__
    return wrapped


def guarded_values(protected, data_classification, authorization_ref):
    """The protected values a provider request must not carry: always RESTRICTED; CONFIDENTIAL unless the
    request is CONFIDENTIAL with an explicit authorization reference."""
    if not isinstance(protected, tuple) or not all(isinstance(p, ProtectedValue) for p in protected):
        raise ContractError('invalid_protected_values', 'protected')
    authorized = data_classification is DataClass.CONFIDENTIAL and authorization_ref is not None
    return tuple(p for p in protected if p.data_class is DataClass.RESTRICTED or not authorized)


@_contract
def research_request(request_id, question, sources, *, deadline, budget, data_classification, protected=(),
                     authorization_ref=None):
    """Build the read-only ProviderRequest for a research step. `sources` is a tuple of (SourceRecord, bytes)
    from the provenance store (content re-checked here). Returns (ProviderRequest, delimiter)."""
    if not isinstance(data_classification, DataClass):
        raise ContractError('invalid_data_classification', 'data_classification')
    if data_classification is DataClass.RESTRICTED:
        raise ContractError('restricted_data_denied', 'data_classification')
    if authorization_ref is not None:
        check_ref(authorization_ref, 'authorization_ref')
    if data_classification is DataClass.CONFIDENTIAL and authorization_ref is None:
        raise ContractError('confidential_needs_authorization', 'authorization_ref')
    guard = guarded_values(protected, data_classification, authorization_ref)
    check_outbound(question, guard, channel='question', max_len=4000)        # the question: secrets checked too
    if not isinstance(sources, tuple):
        raise ContractError('sources_not_tuple', 'sources')
    blocks = tuple(data_block(s, c) for s, c in sources)
    task, token = frame(request_id, question, blocks)   # fenced, bounded (request_too_large)
    for b in blocks:                                    # public pages may quote example keys: values only here
        check_outbound(b.text, guard, channel=b.source_id, secrets=False, max_len=MAX_REQUEST)
    return ProviderRequest(request_id, task, RESEARCH_TOOLS, deadline, data_classification, budget), token


def check_research_request(request):
    """A request is a research request only if it is read-only (the gateway call site checks this)."""
    if not isinstance(request, ProviderRequest) or request.permitted_tools != RESEARCH_TOOLS:
        raise ContractError('research_request_not_read_only', 'permitted_tools')
    return request


def action_events(events):
    """Events by which a research session tried to act (tool call, file change). Any one refuses the session."""
    return tuple(e for e in events if e.type in ACTION_EVENTS)


def accept_research_outcome(outcome):
    """The provider's text answer from a completed, action-free research session, or a ContractError.
    The text is a proposal only (see `proposal_source`)."""
    if action_events(outcome.events):
        raise ContractError('research_action_attempted', 'events')
    if outcome.result.status is not ProviderStatus.COMPLETED:
        raise ContractError('research_not_completed', outcome.result.status.value)
    text = '\n'.join(e.payload.get('text', '') for e in outcome.events
                     if e.type is ProviderEventType.MESSAGE and isinstance(e.payload.get('text'), str))
    if not text.strip():
        raise ContractError('research_empty_answer', 'events')
    return text


@_contract
def proposal_source(*, project_id, source_id, question_id, session_ref, text, rules, now):
    """Register a provider's answer as an AI_PROPOSED source: class F, never evidence for a fact."""
    return register_source(project_id=project_id, source_id=source_id, question_id=question_id,
                           origin=Origin.AI_PROPOSED, locator='ai:' + session_ref, retrieved_at=now,
                           content=text.encode('utf-8'), rules=rules, now=now)


@_contract
def screen_outbound(items, protected, *, project_id, question_id, now, id_prefix):
    """Screen proposed outbound queries and URLs (from a provider answer, a workflow step, anything). Returns
    (allowed, denials). `items` is a tuple of (Channel.QUERY or Channel.URL, text). Every refusal is a denial
    record; nothing refused is returned for use."""
    if not isinstance(items, tuple):
        raise ContractError('items_not_tuple', 'items')
    allowed, denials = [], []
    for i, (channel, text) in enumerate(items, 1):
        check = {Channel.QUERY: check_outbound_query, Channel.URL: check_outbound_url}.get(channel)
        if check is None:
            raise ContractError('invalid_channel', 'items')
        try:
            allowed.append((channel, check(text, protected)))
        except DomainError as exc:
            denials.append(denial_of(exc, project_id=project_id, denial_id='%s-%d' % (id_prefix, i),
                                     question_id=question_id, channel=channel,
                                     text=text if isinstance(text, str) else repr(text), at=now))
    return tuple(allowed), tuple(denials)


def action_denial(outcome, *, project_id, denial_id, question_id, now):
    """The record of a refused research session (tool call or file change attempted)."""
    acted = action_events(outcome.events)
    if not acted:
        raise ContractError('no_action_attempted', 'events')
    summary = ','.join('%d:%s' % (e.sequence, e.type.value) for e in acted)
    return denial_of(DomainError('research_action_attempted', acted[0].type.value.lower()), project_id=project_id,
                     denial_id=denial_id, question_id=question_id, channel=Channel.RESEARCH_ACTION, text=summary,
                     at=now)
