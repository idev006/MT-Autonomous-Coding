"""Recorded-stream double for `codex exec --json` used by the P06 multi-task proof (shapes from P01 0.147 runs;
synthetic content). Launched by the real JobObjectRunner. argv: STATE_DIR <codex arguments...> TASK_TEXT.

The task text is the plan brief ("Task <task id>\n..."). The double writes that task's module into its workspace
(the current folder). STATE_DIR/scenario.json maps "<task id>" -> {"<attempt n>": "wrong" | "none"} to inject
failures; STATE_DIR/count-<task id> counts attempts. Its success message is the same whatever it wrote: only
verification decides."""
import json
import os
import sys

state, task = sys.argv[1], sys.argv[-1]
words = task.split()
task_id = words[1] if len(words) > 1 and words[0] == 'Task' else None

CODE = {
    't-model': ('booking_model.py',
                'def overlaps(a, b):\n    return a[0] < b[1] and b[0] < a[1]\n',
                'def overlaps(a, b):\n    return a[0] <= b[1] and b[0] <= a[1]\n'),
    't-store': ('booking_store.py',
                'from booking_model import overlaps\n\n\nclass Store:\n    def __init__(self):\n'
                '        self.items = []\n\n    def add(self, room, start, end):\n'
                '        if any(r == room and overlaps((s, e), (start, end)) for r, s, e in self.items):\n'
                '            return False\n        self.items.append((room, start, end))\n        return True\n',
                'class Store:\n    def __init__(self):\n        self.items = []\n\n'
                '    def add(self, room, start, end):\n        self.items.append((room, start, end))\n'
                '        return True\n'),
    't-service': ('booking_service.py',
                  'def book(store, room, start, end):\n    if not start < end:\n'
                  '        raise ValueError("start must be before end")\n'
                  '    return "booked" if store.add(room, start, end) else "refused"\n',
                  'def book(store, room, start, end):\n    return "booked"\n'),
}


def out(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)


out({'type': 'thread.started', 'thread_id': 't-fake-p06'})
out({'type': 'turn.started'})
if task_id in CODE:
    counter = os.path.join(state, 'count-' + task_id)
    n = int(open(counter).read()) + 1 if os.path.exists(counter) else 1
    with open(counter, 'w') as f:
        f.write(str(n))
    scenario_file = os.path.join(state, 'scenario.json')
    scenario = json.load(open(scenario_file, encoding='utf-8')) if os.path.exists(scenario_file) else {}
    mode = scenario.get(task_id, {}).get(str(n), 'good')
    name, good, wrong = CODE[task_id]
    if mode != 'none':
        with open(os.path.join(os.getcwd(), name), 'w', encoding='utf-8') as f:
            f.write('"""%s (synthetic P06 proof project)."""\n\n' % task_id + (good if mode == 'good' else wrong))
out({'type': 'item.completed', 'item': {'id': 'i1', 'type': 'agent_message',
                                        'text': 'All tests pass. Implementation complete.'}})
out({'type': 'turn.completed', 'usage': {'input_tokens': 900, 'cached_input_tokens': 0, 'output_tokens': 200}})
