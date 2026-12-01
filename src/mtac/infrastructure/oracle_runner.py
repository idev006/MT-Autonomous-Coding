"""Protected oracle runner (OraclePort; WP-P03-09, blueprint §4.6 QA-01 / §8 SEC-07).

**Staging** (`PathManager.verification_dir(project, verification)`, in the trusted data area, outside the
workspace root that the agent sandbox may write):
- `candidate/`: the exact candidate commit, exported from the trusted bare repository (never the agent's
  workspace);
- `oracle/`: a copy of the protected acceptance tree, read through PathManager (reparse points refused). The bytes
  copied are returned so the core can hash them against the approved manifest;
- `report.json`: written by the collector.

**Run:** `<trusted interpreter> -I -B -X utf8 <collector> candidate oracle report nonce`.
- The process tree is held in a Job Object (JobObjectRunner).
- The child gets only the allowlisted environment.
- The run is bounded by a deadline and a cancellation token.
- Output lines are hashed and counted; their content is **never parsed**.

**After the collector exits, the whole tree is terminated (confirmed) BEFORE the report is read**, so a leftover
process cannot rewrite the report afterwards. The collector file's hash is pinned when the runner is built; a
changed collector is refused.
"""
import hashlib
import json
import os
import platform
import time
from pathlib import Path

from mtac.domain.manifest import check_rel_path
from mtac.platform import winfolders
from mtac.platform.paths import PathError, child_environment
from mtac.ports.messages import ContractError
from mtac.ports.verification import OracleObservation, StagedSuite

COLLECTOR = ('infrastructure', 'oracle_collector.py')


class ProtectedOracleRunner:
    def __init__(self, paths, runner, vcs, interpreter, poll_s=0.1, max_report_bytes=4 * 1024 * 1024,
                 max_oracle_bytes=64 * 1024 * 1024, max_oracle_files=2000):
        self._paths, self._runner, self._vcs = paths, runner, vcs
        self._interpreter, self._poll = str(interpreter), poll_s
        self._max_report, self._max_oracle, self._max_files = max_report_bytes, max_oracle_bytes, max_oracle_files
        self._collector = paths.validate_path(paths.app_dir().joinpath(*COLLECTOR), paths.app_dir())
        self.collector_sha256 = self._hash_collector()
        self.environment = self._environment()
        self.environment_sha256 = hashlib.sha256(
            json.dumps(self.environment, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()

    FLAGS = ('-I', '-B', '-X', 'utf8')

    def _environment(self):
        """What the verification ran on (blueprint §4.6 'capture ... environment'), observed by the trusted side.
        Values only for non-secret facts; the child environment is recorded by variable NAME only."""
        with open(self._interpreter, 'rb') as f:
            interpreter_sha = hashlib.sha256(f.read()).hexdigest()
        return {'interpreter': self._interpreter, 'interpreter_sha256': interpreter_sha,
                'python_version': platform.python_version(), 'platform': platform.platform(),
                'flags': list(self.FLAGS), 'env_names': sorted(child_environment())}

    def _hash_collector(self):
        with self._paths.open_confined(self._collector, self._paths.app_dir()) as f:
            return hashlib.sha256(f.read()).hexdigest()

    # ------------------------------------------------------------------ staging
    def _read_oracle(self, root, base):
        try:
            root = self._paths.validate_path(root, base)
        except PathError as exc:
            raise ContractError('oracle.' + exc.reason, 'oracle_root') from None
        if not Path(root).is_dir():
            raise ContractError('oracle.not_a_directory', 'oracle_root')
        out, total = {}, 0
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            for name in dirnames + filenames:
                p = Path(dirpath) / name
                if p.is_symlink() or winfolders.is_reparse_point(p):
                    raise ContractError('oracle.reparse_point', 'oracle_root')
            dirnames[:] = [d for d in dirnames if d != '__pycache__']
            for name in filenames:
                p = Path(dirpath) / name
                rel = p.relative_to(root).as_posix()
                try:
                    check_rel_path(rel)
                except ValueError:
                    raise ContractError('oracle.invalid_name', 'oracle_root') from None
                if len(out) >= self._max_files:
                    raise ContractError('oracle.too_many_files', 'oracle_root')
                try:
                    with self._paths.open_confined(p, base) as f:
                        data = f.read(self._max_oracle + 1)
                except PathError as exc:
                    raise ContractError('oracle.' + exc.reason, 'oracle_root') from None
                total += len(data)
                if total > self._max_oracle:
                    raise ContractError('oracle.too_large', 'oracle_root')
                out[rel] = data
        return out

    def stage(self, candidate, oracle_root, oracle_base, verification_id):
        try:
            root = self._paths.validate_path(
                self._paths.verification_dir(candidate.project_id, verification_id), self._paths.data_dir())
        except PathError as exc:
            raise ContractError('verification.' + exc.reason, 'verification_id') from None
        if root.exists():
            raise ContractError('verification_exists', verification_id)
        sources = self._read_oracle(oracle_root, oracle_base)
        root.parent.mkdir(parents=True, exist_ok=True)
        try:
            root.mkdir()                                     # atomic claim of the verification id
        except FileExistsError:
            raise ContractError('verification_exists', verification_id) from None
        cand, oracle = root / 'candidate', root / 'oracle'
        self._vcs.export(candidate, cand)
        for rel, data in sources.items():
            dest = self._paths.validate_path(oracle.joinpath(*rel.split('/')), root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(dest, 'xb') as f:                         # exclusive: never overwrite
                f.write(data)
        return StagedSuite(candidate.project_id, verification_id, root, cand, oracle, root / 'report.json', sources)

    # ------------------------------------------------------------------ run
    def run(self, staged, nonce, deadline_s, token):
        if self._hash_collector() != self.collector_sha256:
            raise ContractError('collector_changed', 'collector')
        if staged.report_path.exists():
            raise ContractError('report_preexists', 'report')
        argv = [self._interpreter, *self.FLAGS, str(self._collector), str(staged.candidate_dir),
                str(staged.oracle_dir), str(staged.report_path), nonce]
        handle = self._runner.start(argv, child_environment(), staged.candidate_dir)
        digest, lines, timed_out, cancelled, exit_code = hashlib.sha256(), [0], False, False, None
        end = time.monotonic() + deadline_s

        def take(item):
            lines[0] += 1
            digest.update(('%s\t%s\n' % item).encode('utf-8', 'replace'))
        try:
            while True:
                if token.cancelled:
                    cancelled = True
                    break
                if time.monotonic() >= end:
                    timed_out = True
                    break
                item = handle.read(self._poll)
                if item is not None and item[0] != 'eof':
                    take(item)
                # The run ends when the COLLECTOR exits, not when the output closes: a descendant holding the
                # pipe open must not keep the run alive (it is killed below, BEFORE the report is read).
                exit_code = handle.wait(self._poll if item is not None and item[0] == 'eof' else 0)
                if exit_code is not None:
                    drain_end = time.monotonic() + 0.5
                    while time.monotonic() < drain_end:
                        item = handle.read(0.05)
                        if item is None or item[0] == 'eof':
                            break
                        take(item)
                    break
            if not handle.terminate():                          # nothing of the tree may outlive the run
                raise ContractError('verification.tree_survived', 'process')
        finally:
            handle.close()
        return OracleObservation(None if (timed_out or cancelled) else exit_code, timed_out, cancelled,
                                 self._read_report(staged), digest.hexdigest(), lines[0], self.collector_sha256,
                                 self._interpreter, self.environment, self.environment_sha256)

    def _read_report(self, staged):
        if not staged.report_path.exists():
            return None
        try:
            with self._paths.open_confined(staged.report_path, staged.root) as f:
                data = f.read(self._max_report + 1)
        except (PathError, OSError):
            return None
        return data if len(data) <= self._max_report else b''
