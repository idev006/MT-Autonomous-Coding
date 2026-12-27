"""Client-side durable subscription (WP-P06-08; MT-CP §4–§5; TD-004 rev 2 + R7–R9; COM-004/005/006/026/027/028).

A shell (any UI type) keeps a projection of one run through the unchanged `ApplicationPort`:

- **Snapshot.** `open()` reads `run.tasks`: the run and every task, the stream head H (`as_of_sequence`) and the epoch,
  from one read transaction. The cursor starts at (stream, epoch, H).
- **Replay and live.** `pull()` pages committed events after the cursor through `events()`; `offer()` takes a live
  message (from the relay or anything else). Both go through `_receive`, which applies only the next contiguous
  sequence: a duplicate (sequence at or below the cursor) changes nothing (COM-004); a future sequence is buffered,
  never applied, until the gap is repaired by replay (COM-006). The buffer is bounded; overflow drops the buffer and
  replay refills it from the journal.
- **ACK.** `ack()` sends the CONTROL `subscription.ack` with the last contiguous applied sequence and the epoch the
  client holds (R7). The server keeps one offset per caller and client id (COM-026).
- **Resync.** An unknown topic or schema version (in `pull()`/`offer()`), or an epoch change or a cursor the server
  refuses (detected at `ack()`, the server holding the epoch) raises `ResyncRequired`; the caller takes a fresh
  snapshot (`open()` again). Nothing is skipped silently (COM-028). Epoch change during replay without an ACK is G08
  scope (TD-004 item 3). `known_versions` must list every topic of the project stream, other runs' included.

The projection is the run state plus each task's state; every other durable topic still advances the cursor (no
filtering holes, MT-CP §5).
"""

from mtac.ports.messages import Command, ContractError, Query, ResultStatus

MAX_BUFFER = 256
TASK_TOPICS = frozenset({'task.started', 'task.state_changed', 'task.blocked', 'task.accepted'})
RUN_TOPICS = frozenset({'run.state_changed', 'run.paused', 'run.resumed', 'run.completed', 'run.stopped'})


class ResyncRequired(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason



class Subscription:
    def __init__(self, port, caller, project_id, run_id, client_id, known_versions, new_id, page=200):
        """`known_versions` is {topic: highest schema version this client can decode}; `new_id()` returns a fresh
        UUID string for message and correlation ids (injected: communication stays pure)."""
        self._id = new_id
        self._port, self._caller = port, caller
        self.project_id, self.run_id, self.client_id = project_id, run_id, client_id
        self.stream = 'project:' + project_id
        self._known = dict(known_versions)
        self._page = page
        self.epoch, self.cursor = None, None
        self.run_state, self.tasks = None, {}
        self.applied = []                # sequences applied after the snapshot, in order (test oracle aid)
        self._buffer = {}
        self.duplicates = 0

    # ------------------------------------------------------------------ snapshot
    def open(self):
        res = self._port.query(Query('run.tasks', 1, self._id(), self._id(), self._caller, self.project_id, {},
                                     self.run_id))
        if res.status is not ResultStatus.SUCCEEDED:
            raise ContractError('snapshot_refused', res.error.code if res.error else 'run.tasks')
        r = res.result
        self.epoch, self.cursor = r['epoch'], res.as_of_sequence
        self.run_state = r['state']
        self.tasks = {t['task_id']: t['state'] for t in r['tasks']}
        self.applied, self._buffer = [], {}
        return self

    # ------------------------------------------------------------------ replay and live
    def pull(self):
        """Replay committed events after the cursor until caught up. Returns the number applied."""
        n = 0
        while True:
            batch = self._port.events(self._caller, self.stream, self.cursor, self._page)
            before = self.cursor
            for e in batch:
                n += self._receive(e)
            if len(batch) < self._page or self.cursor == before:
                return n

    def offer(self, event):
        """A live message. Applied only if it is the next contiguous one; a gap triggers replay from the journal."""
        n = self._receive(event)
        if self._buffer:
            n += self.pull()
        return n

    def _receive(self, e):
        if e.stream_id != self.stream:
            raise ContractError('wrong_stream', 'stream_id')
        if e.sequence <= self.cursor:
            self.duplicates += 1                         # COM-004: already applied, changes nothing
            return 0
        if e.sequence > self.cursor + 1:
            if len(self._buffer) >= MAX_BUFFER:
                self._buffer.clear()                     # bounded; replay refills from the journal
            self._buffer[e.sequence] = e                 # COM-006: never applied before the gap is repaired
            return 0
        n = self._apply(e)
        while self.cursor + 1 in self._buffer:
            n += self._apply(self._buffer.pop(self.cursor + 1))
        for seq in [s for s in self._buffer if s <= self.cursor]:
            del self._buffer[seq]
        return n

    def _apply(self, e):
        known = self._known.get(e.topic)
        if known is None or e.schema_version > known:
            raise ResyncRequired('unknown_schema:%s:%d' % (e.topic, e.schema_version))   # COM-028
        if e.run_id == self.run_id:
            if e.topic in TASK_TOPICS:
                self.tasks[e.task_id] = 'IMPLEMENTING' if e.topic == 'task.started' else e.payload['to']
            elif e.topic in RUN_TOPICS:
                self.run_state = e.payload['to']
            elif e.topic == 'run.started':
                self.run_state = 'INITIALIZING'
        self.cursor = e.sequence
        self.applied.append(e.sequence)
        return 1

    # ------------------------------------------------------------------ ACK
    def ack(self):
        res = self._port.dispatch(Command('subscription.ack', 1, self._id(), self._id(), self._caller, self.project_id, {
            'client_id': self.client_id, 'stream_id': self.stream, 'epoch': self.epoch, 'sequence': self.cursor}))
        if res.status is ResultStatus.SUCCEEDED:
            return res.result['last_ack']
        code = res.error.code if res.error else 'unknown'
        if code in ('contract.resync_required',):
            raise ResyncRequired(code)
        raise ContractError('ack_refused', code)
