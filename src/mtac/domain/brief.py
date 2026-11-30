"""INT-01 brief: immutable source records with provenance, source spans and coverage (blueprint §5, DOC-006).

Originals are never overwritten: a Brief only grows, and each source keeps its content hash.
Coverage counts non-whitespace characters, so it works for Thai (no word spaces) and mixed text.
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from mtac.domain.common import (HEX64, DomainError, canonical_hash, check_aware, check_id, check_same_project,
                                check_text)


class SourceKind(Enum):
    CONVERSATION = 'CONVERSATION'
    DOCUMENT = 'DOCUMENT'
    PDF = 'PDF'
    SPREADSHEET = 'SPREADSHEET'
    IMAGE = 'IMAGE'                  # text = recorded transcription/description; binary_sha256 = the file
    SOURCE_CODE = 'SOURCE_CODE'
    ISSUE = 'ISSUE'
    EXISTING_SYSTEM = 'EXISTING_SYSTEM'


@dataclass(frozen=True)
class BriefSource:
    project_id: str
    id: str
    kind: SourceKind
    title: str
    text: str
    provenance: str                  # where it came from: connector, file name, conversation turn
    received_at: datetime
    binary_sha256: str = None
    content_hash: str = field(init=False)

    def __post_init__(self):
        check_id(self.project_id, 'source.project_id')
        check_id(self.id, 'source.id')
        if not isinstance(self.kind, SourceKind):
            raise DomainError('invalid_source_kind', 'source.kind')
        check_text(self.title, 'source.title', 300)
        check_text(self.text, 'source.text', 2_000_000)
        check_text(self.provenance, 'source.provenance', 500)
        check_aware(self.received_at, 'source.received_at')
        if self.binary_sha256 is not None and not (isinstance(self.binary_sha256, str)
                                                   and HEX64.match(self.binary_sha256)):
            raise DomainError('invalid_hash', 'source.binary_sha256')
        if self.kind is SourceKind.IMAGE and self.binary_sha256 is None:
            raise DomainError('binary_hash_required', 'source.binary_sha256')
        object.__setattr__(self, 'content_hash', canonical_hash({'text': self.text, 'binary': self.binary_sha256}))


@dataclass(frozen=True)
class SourceSpan:
    source_id: str
    start: int
    end: int                         # exclusive, in code points

    def __post_init__(self):
        check_id(self.source_id, 'span.source_id')
        if type(self.start) is not int or type(self.end) is not int or not 0 <= self.start < self.end:
            raise DomainError('invalid_span', 'span')


@dataclass(frozen=True)
class Brief:
    project_id: str
    sources: tuple = ()

    def __post_init__(self):
        check_id(self.project_id, 'brief.project_id')

    def add(self, source):
        """Return a new Brief with one more source; an existing source ID is never replaced."""
        if not isinstance(source, BriefSource):
            raise DomainError('invalid_source')
        check_same_project(source.project_id, self.project_id, 'source')
        if any(s.id == source.id for s in self.sources):
            raise DomainError('source_already_recorded', 'source.id')
        return Brief(self.project_id, self.sources + (source,))

    def source(self, source_id):
        for s in self.sources:
            if s.id == source_id:
                return s
        raise DomainError('unknown_source', 'span.source_id')

    def span_text(self, span):
        src = self.source(span.source_id)
        if span.end > len(src.text):
            raise DomainError('span_out_of_range', 'span')
        return src.text[span.start:span.end]


@dataclass(frozen=True)
class Uncovered:
    source_id: str
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class CoverageReport:
    covered: int                     # non-whitespace characters cited by at least one span
    total: int
    uncovered: tuple                 # maximal uncited non-whitespace segments, per source

    @property
    def complete(self):
        return self.covered == self.total

    @property
    def ratio(self):
        return 1.0 if self.total == 0 else self.covered / self.total


def coverage(brief, spans):
    """Which parts of every source are not cited by any span (INT-T01)."""
    marks = {s.id: [False] * len(s.text) for s in brief.sources}
    for span in spans:
        brief.span_text(span)                                 # validates source and range
        m = marks[span.source_id]
        for i in range(span.start, span.end):
            m[i] = True
    covered = total = 0
    uncovered = []
    for s in brief.sources:
        m, run_start = marks[s.id], None
        for i, ch in enumerate(s.text + ' '):
            gap = i < len(s.text) and not ch.isspace() and not m[i]
            if i < len(s.text) and not ch.isspace():
                total += 1
                covered += m[i]
            if gap and run_start is None:
                run_start = i
            elif not gap and run_start is not None and (i >= len(s.text) or m[i]):
                seg = s.text[run_start:i].rstrip()
                uncovered.append(Uncovered(s.id, run_start, run_start + len(seg), seg))
                run_start = None
    return CoverageReport(covered, total, tuple(uncovered))
