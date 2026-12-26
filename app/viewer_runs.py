"""Resolve built-in workspaces and individually registered local project runs."""
from itertools import islice
from pathlib import Path
import re

from brain_store import safe_path
from paths import ROOT
from team_balance import _read_object

RUN_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,159}')


class ViewerRuns:
    def __init__(self, root, home=None):
        self.root = Path(root).resolve()
        # A standalone viewer rooted in an arbitrary workspace stays local.
        if home is None and self.root == ROOT:
            home = Path.home()
        self.home = Path(home).resolve() if home is not None else None
        self._seen = {}

    def directories(self):
        yield safe_path(self.root, self.root / '.orchestration')
        if self.home is not None and self.home / 'openwhispr' != self.root:
            try:
                yield safe_path(self.home, self.home / 'openwhispr' / '.orchestration')
            except (ValueError, OSError):
                # A relocated or linked optional workspace is never followed.
                return

    def _entry(self, identifier):
        return safe_path(self.root, self.root / 'runtime/mission-runs' / (identifier + '.json'))

    def _binding(self, run):
        # Never take a path from a renderer, a worker output or a project search.
        workspace = run.parent.parent
        if (not self.home or workspace.parent != self.home / 'Documents'
                or workspace == self.root or run.parent.name != '.orchestration'
                or not RUN_ID.fullmatch(run.name)):
            raise ValueError('Expected a local Documents project run.')
        safe_path(self.home, run)
        manifest = _read_object(run / 'run.json', 1024 ** 2)
        coordinator = _read_object(run / 'coordinator.json', 1024 ** 2)
        receipt = _read_object(run / 'startup-context.json', 64 * 1024)
        if (not all(row.get('run_id') == run.name for row in (manifest, coordinator, receipt))
                or coordinator.get('workspace') != str(workspace)
                or receipt.get('run') != str(run) or receipt.get('status') != 'prepared'
                or not manifest.get('created_utc') or manifest.get('experiment_parent_run_id')):
            raise ValueError('Run location or startup evidence does not match.')
        return dict(workspace=workspace.name, run_id=run.name, created=manifest['created_utc'])

    def register(self, run):
        """Called after successful startup. A registration grants no lead transfer."""
        if not self.home or run.parent.parent == self.root or run.parent.parent.parent != self.home / 'Documents':
            return False
        from task_store import write_json
        binding = self._binding(run)
        path = self._entry(run.name)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            return _read_object(path, 2048) == binding
        write_json(path, binding)
        return True

    def registered(self, identifier=None):
        if not self.home:
            return
        try:
            index = safe_path(self.root, self.root / 'runtime/mission-runs')
            entries = [self._entry(identifier)] if identifier else islice(index.glob('*.json'), 500)
            for path in entries:
                try:
                    if not RUN_ID.fullmatch(path.stem):
                        continue
                    binding = _read_object(path, 2048)
                    name = binding.get('workspace')
                    if (not isinstance(name, str) or not name or name in ('.', '..')
                            or any(c in name for c in '/\\:') or name.rstrip(' .') != name):
                        continue
                    run = self.home / 'Documents' / name / '.orchestration' / path.stem
                    if self._binding(run) == binding:
                        yield run
                except (OSError, ValueError, RecursionError):
                    continue
        except (OSError, ValueError):
            return

    def resolve(self, identifier):
        if not isinstance(identifier, str) or not RUN_ID.fullmatch(identifier):
            raise ValueError('Choose one exact saved run.')
        matches = []
        for directory in self.directories():
            candidate = safe_path(directory, directory / identifier)
            if candidate.is_dir():
                matches.append(candidate)
        matches.extend(self.registered(identifier))
        if len(matches) != 1:
            raise ValueError('The selected run is missing or ambiguous. Choose another run or retry.')
        run = matches[0]
        for name in ('coordinator.json', 'run.json', 'team-mix.json', 'team-mix.json.lock'):
            safe_path(run, run / name)
        # A tab may still have a draft for a run removed since the last poll.
        if self._seen.setdefault(identifier, run) != run:
            raise ValueError('This run changed workspace. Reopen the viewer and verify the selected run.')
        return run
