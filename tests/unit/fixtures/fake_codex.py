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
