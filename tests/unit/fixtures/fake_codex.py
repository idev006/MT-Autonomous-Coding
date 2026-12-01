"""Recorded-stream double for `codex exec --json` (shapes from P01 0.147 runs; synthetic content). Launched by the
real JobObjectRunner in tests. The mode is the first word of the task text (the last argument)."""
import json
import sys
import time

mode = sys.argv[-1].split()[0] if sys.argv[-1] else 'completed'


def out(obj):
    print(json.dumps(obj), flush=True)


out({'type': 'thread.started', 'thread_id': 't-fake'})
out({'type': 'turn.started'})
if mode == 'completed':
    out({'type': 'item.completed', 'item': {'id': 'i1', 'type': 'agent_message', 'text': 'ทำเสร็จแล้ว'}})
    out({'type': 'turn.completed', 'usage': {'input_tokens': 10, 'cached_input_tokens': 0, 'output_tokens': 5}})
elif mode == 'auth401':
    for i in range(10):                     # real Codex keeps retrying for ~60 s; MTAC must not wait for it
        print('ERROR codex_api::endpoint::responses_websocket: failed to connect to websocket: HTTP error: '
              '401 Unauthorized, url: wss://api.openai.com/v1/responses', file=sys.stderr, flush=True)
        time.sleep(6)
elif mode == 'hang':
    time.sleep(120)
elif mode in ('solve', 'solve-wrong', 'noop'):
    # WP-P03-10 dry run: act like an agent editing its workspace (the current folder), then report success.
    # The "solution" claim in the message is deliberately the same for all three: only verification decides.
    import os
    good = ("def can_book(bookings, room, start, end):\n"
            "    if not start < end:\n"
            "        raise ValueError('start must be before end')\n"
            "    return not any(r == room and start < b_end and b_start < end for r, b_start, b_end in bookings)\n")
    if mode != 'noop':
        code = good if mode == 'solve' else good.replace('start < b_end and b_start < end',
                                                         'start <= b_end and b_start <= end')
        with open(os.path.join(os.getcwd(), 'booking.py'), 'w', encoding='utf-8') as f:
            f.write('"""Meeting-room booking (synthetic P03 slice project)."""\n\n\n' + code)
    out({'type': 'item.completed', 'item': {'id': 'i1', 'type': 'agent_message',
                                            'text': 'All tests pass. Implementation complete.'}})
    out({'type': 'turn.completed', 'usage': {'input_tokens': 1200, 'cached_input_tokens': 0, 'output_tokens': 300}})
