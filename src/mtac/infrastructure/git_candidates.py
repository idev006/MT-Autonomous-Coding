"""Git candidates (MAC-016 GIT-01; blueprint §8: "Git worktree is convenience, not security; separate
clone/snapshot for untrusted agent, no writable shared Git metadata").

- Each project's history lives in a TRUSTED bare repository under PathManager.data_dir()/repos (imported with
  `clone --bare --no-local --no-hardlinks`, so nothing is shared with the source repository).
- An attempt workspace (PathManager.workspace_dir(project)/attempts/<attempt>) is a plain checkout of the exact
  base commit with NO Git metadata in it: the agent has no hooks, config, filters or index to tamper with.
- Capture runs Git from the trusted side (`--git-dir` trusted, `--work-tree` the attempt, a per-attempt index in the
  trusted area) with system and global config ignored, hooks pointed at an empty trusted folder, fsmonitor off.
  Before adding anything the workspace is re-hashed through PathManager: any reparse point/junction or any `.git`
  entry the agent planted rejects the candidate.
- Capture hygiene (WP-P04-00, G03 C-5): interpreter caches (`__pycache__/`, `*.pyc`, `*.pyo`) are never added to a
  candidate. They are by-products of whatever interpreter ran in the sandbox, not reviewed source. The paths
  left out are returned in `Candidate.excluded` and counted in the candidate commit message (trusted record).
- The candidate is a commit whose parent is the base, with a fixed MTAC identity, under the write-once ref
  refs/mtac/candidates/<run>/<attempt>. `verify` re-reads the ref and requires the exact SHA.
"""
import subprocess
from pathlib import Path

from mtac.platform.paths import PathError, child_environment
from mtac.ports.messages import ContractError
from mtac.ports.vcs import AttemptWorkspace, Candidate, check_sha

GIT_SAFE = ('-c', 'core.fsmonitor=false', '-c', 'core.autocrlf=false', '-c', 'core.symlinks=false',
            '-c', 'core.longpaths=true', '-c', 'commit.gpgsign=false', '-c', 'protocol.file.allow=always')
CACHE_EXCLUDES = (':(exclude,glob)**/__pycache__/**', ':(exclude,glob,icase)**/*.pyc',
                  ':(exclude,glob,icase)**/*.pyo')


def is_interpreter_cache(rel):
    """True for a workspace-relative path ('/'-separated) that is an interpreter cache (pure)."""
    parts = rel.split('/')
    return '__pycache__' in parts[:-1] or parts[-1].lower().endswith(('.pyc', '.pyo'))


IDENTITY = {'GIT_AUTHOR_NAME': 'MTAC candidate capture', 'GIT_AUTHOR_EMAIL': 'mtac@invalid',
            'GIT_COMMITTER_NAME': 'MTAC candidate capture', 'GIT_COMMITTER_EMAIL': 'mtac@invalid'}


class GitCandidates:
    def __init__(self, paths, git_exe, hasher, timeout_s=120):
        self._paths, self._git_exe, self._hasher, self._timeout = paths, git_exe, hasher, timeout_s
        self._root = paths.validate_path(paths.data_dir() / 'repos', paths.data_dir())

    # --- trusted locations ---
    def _bare(self, project_id):
        return self._paths.validate_path(self._root / ('%s.git' % project_id), self._paths.data_dir())

    def _index(self, project_id, attempt_id):
        return self._paths.validate_path(self._root / 'index' / ('%s--%s' % (project_id, attempt_id)),
                                         self._paths.data_dir())

    def _env(self, extra=None):
        empty = self._root / 'empty-config'
        hooks = self._root / 'no-hooks'
        hooks.mkdir(parents=True, exist_ok=True)
        if not empty.exists():
            empty.write_text('', encoding='utf-8')
        env = {'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': str(empty), 'GIT_TERMINAL_PROMPT': '0',
               'GIT_OPTIONAL_LOCKS': '0'}
        env.update(extra or {})
        return child_environment(env), hooks

    def _git(self, args, git_dir=None, work_tree=None, index=None, extra_env=None, check=True):
        env, hooks = self._env(extra_env)
        if index is not None:
            env['GIT_INDEX_FILE'] = str(index)
        argv = [self._git_exe, *GIT_SAFE, '-c', 'core.hooksPath=%s' % hooks]
        if git_dir is not None:
            argv += ['--git-dir', str(git_dir)]
        if work_tree is not None:
            argv += ['--work-tree', str(work_tree)]
        r = subprocess.run(argv + list(args), env=env, capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=self._timeout, stdin=subprocess.DEVNULL)
        if check and r.returncode != 0:
            raise ContractError('git.' + (args[0] if args else 'call') + '_failed', 'git')
        return r.stdout.strip()

    # --- import (trusted setup) ---
    def import_source(self, project_id, source_repo):
        bare = self._bare(project_id)
        if bare.exists():
            raise ContractError('repo_exists', project_id)
        bare.parent.mkdir(parents=True, exist_ok=True)
        self._git(['clone', '--bare', '--no-local', '--no-hardlinks', '--quiet', str(source_repo), str(bare)])
        return bare

    def has_commit(self, project_id, sha):
        check_sha(sha, 'commit')
        out = self._git(['rev-parse', '--verify', '--quiet', sha + '^{commit}'], git_dir=self._bare(project_id),
                        check=False)
        return out == sha

    # --- attempts ---
    def prepare(self, project_id, attempt_id, base_commit):
        if not self.has_commit(project_id, base_commit):
            raise ContractError('base_commit_unknown', 'base_commit')
        try:
            work = self._paths.validate_path(self._paths.workspace_dir(project_id) / 'attempts' / attempt_id,
                                             self._paths.roots.workspace_root)
        except PathError as exc:
            raise ContractError('workspace.' + exc.reason, 'attempt_id') from None
        if work.exists():
            raise ContractError('attempt_workspace_exists', attempt_id)
        work.mkdir(parents=True)
        index = self._index(project_id, attempt_id)
        index.parent.mkdir(parents=True, exist_ok=True)
        bare = self._bare(project_id)
        self._git(['read-tree', base_commit], git_dir=bare, work_tree=work, index=index)
        self._git(['checkout-index', '--all', '--force'], git_dir=bare, work_tree=work, index=index)
        if (work / '.git').exists():
            raise ContractError('workspace_has_git_metadata', attempt_id)
        return AttemptWorkspace(project_id, attempt_id, base_commit, work)

    def capture(self, workspace, run_id, when):
        """Immutable candidate from the attempt workspace. `when` is the aware UTC capture time."""
        try:
            files = self._hasher.snapshot(workspace.path, self._paths.roots.workspace_root)
        except ContractError as exc:
            raise ContractError('candidate.' + exc.reason.replace('tree.', ''), 'workspace') from None
        if any('.git' in rel.split('/') for rel in files) or (Path(workspace.path) / '.git').exists():
            raise ContractError('candidate.git_metadata', 'workspace')
        excluded = tuple(sorted(rel for rel in files if is_interpreter_cache(rel)))
        bare, index = self._bare(workspace.project_id), self._index(workspace.project_id, workspace.attempt_id)
        ref = 'refs/mtac/candidates/%s/%s' % (run_id, workspace.attempt_id)
        if self._git(['rev-parse', '--verify', '--quiet', ref], git_dir=bare, check=False):
            raise ContractError('candidate_exists', ref)                       # write-once
        self._git(['add', '--all', '--', '.', *CACHE_EXCLUDES], git_dir=bare, work_tree=workspace.path, index=index)
        tree = self._git(['write-tree'], git_dir=bare, index=index)
        base_tree = self._git(['rev-parse', workspace.base_commit + '^{tree}'], git_dir=bare)
        if tree == base_tree:
            raise ContractError('candidate.empty', 'workspace')
        if when.utcoffset() is None or when.utcoffset().total_seconds() != 0:
            raise ContractError('naive_or_missing_time', 'when')
        stamp = when.replace(microsecond=0).isoformat()                       # ISO 8601 with +00:00
        env = dict(IDENTITY, GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        msg = 'MTAC candidate run=%s attempt=%s base=%s excluded-caches=%d' % (
            run_id, workspace.attempt_id, workspace.base_commit, len(excluded))
        commit = self._git(['commit-tree', tree, '-p', workspace.base_commit, '-m', msg], git_dir=bare,
                           extra_env=env)
        self._git(['update-ref', ref, commit, '0' * 40], git_dir=bare)          # fails if the ref appeared
        raw = self._git(['diff-tree', '--no-commit-id', '--name-status', '-r', '-z', workspace.base_commit, commit],
                        git_dir=bare)
        parts = [p for p in raw.split('\0') if p]
        changes = tuple((parts[i], parts[i + 1]) for i in range(0, len(parts) - 1, 2))
        if any(is_interpreter_cache(rel) for _, rel in changes):
            raise ContractError('candidate.cache_captured', 'workspace')     # the exclusion must have held
        return Candidate(workspace.project_id, run_id, workspace.attempt_id, workspace.base_commit, commit, tree,
                         ref, changes, excluded)

    def export(self, candidate, dest):
        """Check out exactly the candidate commit, from the trusted repository, into an empty trusted folder
        (used by protected verification: tests run on the captured candidate, never on the agent's workspace)."""
        if not self.verify(candidate):
            raise ContractError('candidate_unverified', candidate.ref)
        dest = self._paths.validate_path(dest, self._paths.data_dir())
        if dest.exists() and any(dest.iterdir()):
            raise ContractError('export_not_empty', 'dest')
        dest.mkdir(parents=True, exist_ok=True)
        # one index per verification area (its folder name is the unique verification id): concurrent exports in
        # one project never share an index, so one candidate's files can never land in another's export
        index = self._index(candidate.project_id, 'export-' + dest.parent.name)
        if index.exists():
            raise ContractError('export_index_in_use', 'dest')
        index.parent.mkdir(parents=True, exist_ok=True)
        bare = self._bare(candidate.project_id)
        try:
            self._git(['read-tree', candidate.commit], git_dir=bare, work_tree=dest, index=index)
            self._git(['checkout-index', '--all', '--force'], git_dir=bare, work_tree=dest, index=index)
            if self._git(['write-tree'], git_dir=bare, index=index) != candidate.tree:
                raise ContractError('export_tree_mismatch', 'dest')            # exactly this tree was written
        finally:
            index.unlink(missing_ok=True)

    def verify(self, candidate):
        """The ref still names exactly this commit, with exactly this tree and parent."""
        bare = self._bare(candidate.project_id)
        if self._git(['rev-parse', '--verify', '--quiet', candidate.ref], git_dir=bare, check=False) != \
                candidate.commit:
            return False
        if self._git(['rev-parse', candidate.commit + '^{tree}'], git_dir=bare, check=False) != candidate.tree:
            return False
        return self._git(['rev-parse', candidate.commit + '^1'], git_dir=bare, check=False) == candidate.base_commit
