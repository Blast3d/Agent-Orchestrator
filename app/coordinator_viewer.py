"""Local, read-only coordinator history with deliberate console interaction."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.parse import parse_qs, urlsplit

from brain_dashboard import DashboardHandler, DashboardServer
from claude_models import require_model_allowed
from coordinator_handoff import Coordinator, FINISHED_RUN_STATUSES
from coordinator_transfer import CLAUDE, HIDDEN, open_viewer
from coordinator_interaction import (codex_interaction, codex_support,
                                     open_codex_conversation, transcript_source)
from paths import ROOT
from usage_guard import file_lock, write_json
from start_usage_monitor import monitor_status, set_monitor_enabled
from viewer_runs import ViewerRuns

SERVICE = 'orchestrator-unified-workspace'
UUID = re.compile(r'[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}')
SHORT_ID = re.compile(r'[a-f0-9]{8}')
MAX_HISTORY_BYTES = 512 * 1024
CURRENT_SECONDS = 24 * 3600
RECENT_SECONDS = 7 * 24 * 3600


def now():
    return datetime.now(timezone.utc).isoformat()


def parse_time(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def modified_at(path):
    try:
        return datetime.fromtimestamp(Path(path).stat().st_mtime, timezone.utc)
    except OSError:
        return None


def run_grouping(manifest, run_status, last_activity, current_time):
    """Picker group and idle flag: experiments apart, then current, recent and archived by last activity."""
    experiment = bool(manifest.get('experiment_parent_run_id') or manifest.get('experiment_condition_id')
                      or manifest.get('experiment_family')
                      or str(manifest.get('project_id') or '').startswith('experiment-'))
    finished = str(run_status).lower() in FINISHED_RUN_STATUSES
    age = (current_time - last_activity).total_seconds() if last_activity else None
    idle_since = last_activity.isoformat() if not finished and age is not None and age > CURRENT_SECONDS else None
    if experiment:
        group = 'experiments'
    elif not finished and age is not None and age <= CURRENT_SECONDS:
        group = 'current'
    elif age is not None and age <= RECENT_SECONDS:
        group = 'recent'
    else:
        group = 'archived'
    return group, experiment, idle_since


def contained(base, path):
    base, path = Path(base).resolve(), Path(path).resolve()
    if not path.is_relative_to(base):
        raise ValueError('Selected file is outside the permitted folder.')
    return path


def object_file(path, maximum=1024 * 1024):
    with Path(path).open('rb') as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError('Saved metadata exceeds the viewer limit.')
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError('Saved metadata is not an object.')
    return value


def visible_message(row, provider, offset):
    if not isinstance(row, dict):
        return None
    if provider == 'codex':
        if row.get('type') != 'response_item':
            return None
        message = row.get('payload', {})
        if not isinstance(message, dict) or message.get('type') != 'message':
            return None
        if message.get('channel') not in (None, 'final', 'commentary'):
            return None
        role = message.get('role')
    else:
        role = row.get('type')
        message = row.get('message', {})
    if role not in ('user', 'assistant') or not isinstance(message, dict):
        return None
    content = message.get('content', [])
    if isinstance(content, str):
        content = [{'type': 'text', 'text': content}]
    if not isinstance(content, list):
        return None
    text = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get('type') in ('text', 'input_text', 'output_text') and isinstance(block.get('text'), str):
            text.append(block['text'])
        elif block.get('type') in ('image', 'input_image'):
            text.append('[Image attachment — open the original session to view it.]')
    if not text:
        return None
    return {'id': str(offset), 'role': role, 'text': '\n\n'.join(text),
            'timestamp': row.get('timestamp'), 'kind': 'message'}


def history_page(path, provider, before=None, limit=40):
    """Read one bounded window backwards; cursors are byte boundaries, not line counts.

    Tool payloads and private reasoning are never returned. A partial final record
    is retried when the latest page refreshes. No index or transcript copy is made.
    """
    notices = []
    with Path(path).open('rb') as stream:
        stat = os.fstat(stream.fileno())
        # Identity stays stable while a transcript grows, including tiny fixtures.
        identity = hashlib.sha256((str(Path(path).resolve()) + ':' + str(stat.st_ino)).encode()
                                  + stream.readline(4096)).hexdigest()[:20]
        end = stat.st_size
        if before is not None:
            match = re.fullmatch(r'([0-9]{1,20}):([a-f0-9]{20})', str(before))
            if not match or match[2] != identity or int(match[1]) > end:
                raise ValueError('History changed. Refresh the latest conversation before loading older messages.')
            end = int(match[1])
        start = max(0, end - MAX_HISTORY_BYTES)
        stream.seek(start)
        data = stream.read(end - start)
        if start:
            # Do not mistake a suffix of a JSON record for a complete record.
            stream.seek(start - 1)
            if stream.read(1) != b'\n':
                boundary = data.find(b'\n')
                if boundary < 0:
                    notices.append('An oversized record crosses this page. Continue to older history; open the original session for that record.')
                    return {'available': True, 'messages': [], 'before': f'{start}:{identity}', 'has_more': True,
                            'notice': ' '.join(notices), 'revision': f'{identity}:{stat.st_size}:{stat.st_mtime_ns}'}
                if boundary + 1 == len(data):
                    notices.append('An oversized record crosses this page. Continue to older history; open the original session for that record.')
                    return {'available': True, 'messages': [], 'before': f'{start}:{identity}', 'has_more': True,
                            'notice': ' '.join(notices), 'revision': f'{identity}:{stat.st_size}:{stat.st_mtime_ns}'}
                start += boundary + 1
                data = data[boundary + 1:]
        lines = data.splitlines(keepends=True)
        position = end
        messages = []
        cursor = start
        for line in reversed(lines):
            position -= len(line)
            if not line.endswith(b'\n'):
                notices.append('The newest record is still being saved; it will appear after refresh.')
                continue
            try:
                row = json.loads(line)
            except (ValueError, UnicodeError):
                notices.append('An unreadable saved record was skipped.')
                continue
            item = visible_message(row, provider, position)
            if item:
                messages.append(item)
                if len(messages) >= limit:
                    cursor = position
                    break
    return {'available': True, 'messages': list(reversed(messages)),
            'before': f'{cursor}:{identity}' if cursor else None, 'has_more': cursor > 0,
            'notice': ' '.join(dict.fromkeys(notices)), 'revision': f'{identity}:{stat.st_size}:{stat.st_mtime_ns}'}


class ViewerStore:
    def __init__(self, root, home=None, collector=None, opener=None, async_listing=True,
                 codex_opener=None, codex_capability=None, clock=None):
        self.root = Path(root).resolve()
        self.run_locations = ViewerRuns(self.root, home)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.home = Path(home or Path.home()).resolve()
        self.collector = collector or self._collect
        self._custom_collector = collector
        self._project_store = None
        self.opener = opener or open_viewer
        self.codex_opener = codex_opener or open_codex_conversation
        self.codex_capability = codex_capability or (lambda: codex_support(self.home))
        self._codex_support = None
        self._codex_support_checked = 0
        self._lock = threading.Lock()
        self._cache = None
        self._collected = 0
        self._opened = {}
        self._collection_lock = threading.Lock()
        self._collecting = False
        self._cli_cache = None
        self._cli_checked = 0
        self.async_listing = async_listing

    def _collect(self):
        from dispatch_worker import worker_environment
        result = subprocess.run([str(CLAUDE), 'agents', '--json', '--all', '--cwd', str(self.root)],
                                capture_output=True, text=True, encoding='utf-8', timeout=15,
                                creationflags=HIDDEN, env=worker_environment())
        if result.returncode:
            raise RuntimeError('Claude session status could not be read.')
        value = json.loads(result.stdout)
        if not isinstance(value, list):
            raise RuntimeError('Claude returned an unsupported session listing.')
        return value

    def _refresh_listing(self):
        # Never hold the page-state lock while waiting for the CLI. History and
        # checkpoint reads must remain responsive even when the daemon hangs.
        with self._collection_lock:
            try:
                rows = self.collector()
                if not isinstance(rows, list):
                    raise ValueError('Invalid listing')
                value = {'rows': rows, 'checked_at': now(), 'error': None}
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                value = {'rows': [], 'checked_at': now(),
                         'error': 'Live Claude status is unavailable. Saved history remains readable.'}
            with self._lock:
                self._cache = value
                self._collected = time.monotonic()
                self._collecting = False
            return value

    def listing(self, force=False):
        if force or not self.async_listing:
            with self._lock:
                if not force and self._cache and time.monotonic() - self._collected < 5:
                    return dict(self._cache, refreshing=False)
            return dict(self._refresh_listing(), refreshing=False)
        with self._lock:
            if not self._collecting and (self._cache is None or time.monotonic() - self._collected >= 5):
                self._collecting = True
                threading.Thread(target=self._refresh_listing, daemon=True).start()
            return dict(self._cache or {'rows': [], 'checked_at': None, 'error': None},
                        refreshing=self._collecting)

    def run_path(self, run_id):
        return self.run_locations.resolve(run_id)

    def _read_state(self, path):
        manifest = object_file(path / 'run.json')
        if manifest.get('run_id') != path.name:
            raise ValueError('The saved manifest belongs to another run.')
        return Coordinator(path).read(), manifest

    def state(self, run_id):
        return self._read_state(self.run_path(run_id))

    def runs(self):
        rows, errors = [], []
        names = {entry.name for parent in self.run_locations.directories() if parent.is_dir()
                 for entry in parent.iterdir() if entry.is_dir()}
        names.update(path.name for path in self.run_locations.registered())
        for name in sorted(names):
            try:
                path = self.run_path(name)
                state, manifest = self._read_state(path)
                rows.append(self.summary(state, manifest, path=path))
            except (OSError, ValueError, KeyError, TypeError):
                errors.append({'id': name, 'error': 'Saved coordinator state needs recovery.'})
        rows.sort(key=lambda row: str(row.get('last_activity_at') or row.get('checkpoint_at') or ''), reverse=True)
        return {'runs': rows, 'errors': errors, 'checked_at': self.clock().isoformat(), 'model_calls': 0}

    def summary(self, state, manifest, *, path=None):
        from local_services import memory_projects
        from lead_selection import LEADS, lead_for_owner
        lead = lead_for_owner(state['owner'])
        # Last activity is the newest checkpoint or coordinator write, so an old
        # "planning" run no longer reads as live just because nobody closed it.
        path = path or self.run_path(state['run_id'])
        times = [t for t in (parse_time(state.get('checkpoint_at')),
                             modified_at(path / 'coordinator.json')) if t]
        last = max(times) if times else None
        run_status = manifest.get('status', 'unknown')
        group, experiment, idle_since = run_grouping(manifest, run_status, last, self.clock())
        objective = str(state['checkpoint'].get('objective') or manifest.get('objective') or '').strip()
        title = manifest.get('display_name').strip() if isinstance(manifest.get('display_name'), str) else ''
        title = title or (objective.splitlines()[0] if objective else '')
        return {**{key: state.get(key) for key in ('owner', 'session', 'generation', 'status', 'checkpoint_at')},
                'lead': lead, 'lead_label': LEADS[lead]['label'],
                'id': state['run_id'], 'objective': state['checkpoint']['objective'], 'title': title[:160],
                'memory_projects': memory_projects(self.root, state['run_id'], manifest),
                'run_status': run_status, 'last_activity_at': last.isoformat() if last else None,
                'group': group, 'experiment': experiment, 'idle_since': idle_since,
                'background_id': state.get('handoff', {}).get('launch', {}).get('background_id')}

    def _job(self, identifier):
        if not isinstance(identifier, str) or not SHORT_ID.fullmatch(identifier):
            return {}
        path = contained(self.home / '.claude', self.home / '.claude/jobs' / identifier / 'state.json')
        try:
            value = object_file(path)
            if Path(value.get('cwd', '')).resolve() != self.root:
                return {'identity_error': 'Saved session metadata belongs to a different workspace.'}
            if value.get('daemonShort') and value['daemonShort'] != identifier:
                return {'identity_error': 'Saved session identifiers disagree.'}
            return value
        except (OSError, ValueError, TypeError):
            return {}

    def _binding(self, state):
        path = self.run_path(state['run_id'])
        try:
            binding = object_file(contained(path, path / 'viewer-session.json'))
            if binding.get('owner') == state['owner'] and binding.get('session') == state['session']:
                return binding
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def _claude(self, state, force=False):
        listing = self.listing(force)
        handoff = state.get('handoff', {})
        launch = handoff.get('launch', {})
        # Older handoffs did not save the model; they launched Fable explicitly.
        model = launch.get('model') or handoff.get('receiving_model') or 'claude-fable-5'
        model_label = next((family.title() for family in ('opus', 'sonnet', 'fable')
                            if family in str(model).lower()), str(model))
        permission_error = None
        try:
            require_model_allowed(model)
        except ValueError as exc:
            permission_error = str(exc)
        identifier = launch.get('background_id')
        # A pending receiver is visible during transfer; an unrelated old handoff is not.
        eligible = state['owner'] == 'fable' or state['status'] == 'handoff_ready'
        rows = [row for row in listing['rows'] if isinstance(row, dict) and row.get('kind') == 'background'
                and isinstance(row.get('id'), str) and SHORT_ID.fullmatch(row['id'])
                and isinstance(row.get('cwd'), str) and Path(row['cwd']).resolve() == self.root]
        if not eligible:
            rows, identifier = [], None
        if identifier:
            matches = [row for row in rows if row['id'] == identifier]
        else:
            expected = launch.get('name') or (
                ('Claude ' + model_label + ' coordinator ' if model_label in ('Opus', 'Sonnet') else 'Fable coordinator ')
                + str(handoff.get('id', ''))[:8])
            matches = [row for row in rows if handoff.get('id') and row.get('name') == expected]
            if len(matches) == 1:
                identifier = matches[0]['id']
            elif not matches and eligible and handoff.get('id'):
                # Recover an old receipt after the daemon exits, without selecting another session.
                candidates = []
                for path in (self.home / '.claude/jobs').glob('*/state.json'):
                    job = self._job(path.parent.name)
                    try:
                        intent = json.loads(job.get('intent', '{}'))
                    except (ValueError, TypeError):
                        continue
                    if (isinstance(intent, dict) and intent.get('handoff_id') == handoff['id']
                            and Path(intent.get('run_directory', '')).resolve() == self.run_path(state['run_id'])):
                        candidates.append(path.parent.name)
                if len(candidates) == 1:
                    identifier = candidates[0]
        row = matches[0] if len(matches) == 1 else {}
        job = self._job(identifier)
        # A session can switch models after launch. A saved Opus receipt must
        # not authorize interaction with a session now reporting paused Fable.
        for reported_model in (row.get('model'), job.get('model')):
            if reported_model:
                try:
                    require_model_allowed(reported_model)
                except ValueError as exc:
                    permission_error = str(exc)
        actual = row.get('sessionId') or job.get('sessionId')
        identity_error = job.get('identity_error')
        if not isinstance(actual, str) or not UUID.fullmatch(actual):
            actual = None
        if row.get('sessionId') and job.get('sessionId') and row['sessionId'] != job['sessionId']:
            identity_error = 'Saved and live session identifiers disagree.'
        if identity_error:
            row, actual = {}, None
        waiting = row.get('waitingFor') or job.get('waitingFor')
        live_state = str(row.get('state') or row.get('status') or '')
        if not waiting and re.search(r'wait|permission|approval|needs.input', live_state, re.I):
            waiting = live_state
        fallback = 'unavailable' if listing['error'] else 'checking' if listing.get('refreshing') else 'archived'
        terminal = {'done', 'completed', 'stopped', 'exited', 'failed', 'killed', 'archived', 'expired', 'cancelled', 'canceled'}
        ended = (str(row.get('status', '')).lower() in terminal
                 or str(row.get('state', '')).lower() in terminal)
        active_states = {'running', 'working', 'active', 'idle', 'waiting', 'waiting_for_input',
                         'waiting-for-input', 'needs_input', 'needs-input', 'attached', 'detached',
                         'starting', 'thinking', 'busy', 'permission', 'approval'}
        recognized = (str(row.get('status', '')).lower() in active_states
                      or str(row.get('state', '')).lower() in active_states
                      or bool(waiting and row))
        if identity_error:
            reason = identity_error + ' Refresh after recovering the correct session mapping.'
        elif permission_error:
            reason = permission_error + ' Saved history remains available.'
        elif listing['error']:
            reason = 'Live Claude status could not be confirmed. Saved history is available; refresh to retry the status check.'
        elif listing.get('refreshing') and listing['checked_at'] is None:
            reason = 'Checking the exact Claude session. The console becomes available when that check finishes.'
        elif not identifier:
            reason = 'This run has no confirmed Claude background session to attach.'
        elif not row:
            reason = 'The saved Claude session is no longer listed as available. Its saved history can still be viewed.'
        elif not actual:
            reason = 'Claude did not provide an exact conversation identity. Refresh before opening its console.'
        elif ended:
            reason = 'This Claude session has ended. Its saved history remains readable; there is no running console to attach.'
        elif not recognized:
            reason = 'Claude reported an unrecognized session state. Refresh before opening its console.'
        else:
            reason = 'Open the exact existing Claude session in a terminal to send messages and answer approvals.'
        can_attach = bool(row and actual and not listing['error'] and not permission_error and not ended and recognized)
        return {'name': 'Claude / ' + model_label, 'model': model,
                'status': row.get('status') or row.get('state') or fallback,
                'state': row.get('state') or job.get('state', 'unknown'),
                'waiting_for': waiting,
                'checked_at': listing['checked_at'], 'error': identity_error or listing['error'],
                'refreshing': listing.get('refreshing', False),
                'background_id': identifier, 'session_id': actual,
                'can_attach': can_attach,
                'interaction': {'kind': 'claude_console', 'label': 'Open ' + model_label + ' console',
                                'available': can_attach, 'reason': reason,
                                'session_id': actual, 'background_id': identifier},
                'history_available': False, 'history_note': '', 'format': 'claude'}

    def _transcript(self, provider):
        actual = provider.get('session_id')
        if not isinstance(actual, str) or not UUID.fullmatch(actual):
            return None
        if provider['format'] == 'claude':
            project = re.sub(r'[^a-zA-Z0-9-]', '-', str(self.root))
            base = self.home / '.claude/projects'
            path = contained(base, base / project / (actual + '.jsonl'))
            return path if path.is_file() else None
        base = self.home / '.codex/sessions'
        paths = list(base.glob('**/rollout-*' + actual + '.jsonl'))
        if len(paths) != 1:
            return None
        path = contained(base, paths[0])
        # Verify metadata instead of relying only on a filename match.
        with path.open('rb') as stream:
            line = stream.readline(65537)
        if len(line) > 65536:
            return None
        row = json.loads(line)
        if row.get('type') != 'session_meta' or row.get('payload', {}).get('id') != actual:
            return None
        return path

    def _provider_store(self, state):
        # Claude listings, job cwd and transcript folders belong to the run
        # workspace. Never reuse a cached listing from the application root.
        workspace = self.run_path(state['run_id']).parent.parent
        if workspace == self.root:
            return self
        with self._lock:
            if self._project_store is None:
                self._project_store = ViewerStore(workspace, home=self.home, collector=self._custom_collector,
                    async_listing=self.async_listing, codex_capability=self.codex_capability, clock=self.clock)
            return self._project_store

    def provider(self, state, force=False):
        from lead_selection import CODEX_LEADS, LEADS
        binding = self._binding(state)
        pending_codex = (state['status'] == 'handoff_ready'
                         and state.get('handoff', {}).get('to') in CODEX_LEADS)
        target = state.get('handoff', {}).get('to') if state['status'] == 'handoff_ready' else state['owner']
        if target in ('neon', 'carbon'):
            model = LEADS[target]['model']
            provider = {'name': 'Antigravity / ' + LEADS[target]['model_label'], 'format': 'antigravity',
                        'status': 'awaiting claim' if state['status'] == 'handoff_ready' else 'checkpoint only',
                        'state': 'unknown', 'session_id': None, 'background_id': None, 'checked_at': now(),
                        'waiting_for': None, 'error': None, 'can_attach': False, 'history_available': False,
                        'history_note': f'Continue this run in Antigravity with {model}.'}
            active = state['status'] == 'active'
            provider['interaction'] = {'kind': 'antigravity_lead', 'label': 'Open Antigravity lead',
                                       'available': active, 'session_id': state['session'], 'background_id': None,
                                       'reason': f'Open the {model} coordinator for this run.' if active
                                       else 'The receiving Antigravity session must claim this handoff.'}
        elif pending_codex:
            target = state['handoff']['to']
            launch_status = state['handoff'].get('launch', {}).get('status')
            model = state['handoff'].get('receiving_model') or LEADS[target]['model']
            note = {
                'launching': f'The launch intent for {model} is saved. Awaiting a launch receipt or claim.',
                'submitted': f'The {model} console was opened. Awaiting its claim for this run.',
                'uncertain': f'The {model} launch is uncertain. Check its console and claim status before recovery.',
            }.get(launch_status, f'A Codex session running {model} must claim this handoff before it can coordinate.')
            provider = {'name': 'Codex / ' + LEADS[target]['label'], 'format': 'codex', 'status': 'awaiting claim',
                        'state': 'unknown', 'session_id': None, 'background_id': None, 'checked_at': now(),
                        'waiting_for': None, 'error': None, 'can_attach': False, 'history_available': False,
                        'history_note': note}
        elif state['owner'] in CODEX_LEADS and state['status'] != 'handoff_ready':
            provider = {'name': 'Codex / ' + LEADS[state['owner']]['label'], 'format': 'codex', 'status': 'checkpoint only', 'state': 'unknown',
                        'session_id': binding.get('session_id') if binding.get('provider') == 'codex' else None,
                        'background_id': None, 'checked_at': now(), 'waiting_for': None, 'error': None,
                        'can_attach': False, 'history_available': False,
                        'history_note': 'Send messages and answer approvals in the original Codex conversation. Live execution status is not exposed by this viewer.'}
        elif state['owner'] == 'fable' or state['status'] == 'handoff_ready':
            provider = self._claude(state, force)
        else:
            provider = {'name': str(state['owner']), 'format': 'unknown', 'status': 'unsupported',
                        'state': 'unknown', 'session_id': None, 'background_id': None,
                        'checked_at': now(), 'waiting_for': None, 'error': None,
                        'can_attach': False, 'history_available': False, 'history_note': '',
                        'interaction': {'kind': 'unavailable', 'label': 'Interaction unavailable',
                                        'available': False, 'session_id': None, 'background_id': None,
                                        'reason': 'Continue in this coordinator provider\'s original application.'}}
        path = None
        try:
            path = self._transcript(provider)
            provider['history_available'] = bool(path)
        except (OSError, ValueError, TypeError):
            provider['history_available'] = False
        # When the lead's saved conversation last changed; not a live-process signal.
        updated = modified_at(path) if path else None
        provider['history_updated_at'] = updated.isoformat() if updated else None
        if provider['format'] == 'codex':
            if self._codex_support is None or force or time.monotonic() - self._codex_support_checked >= 30:
                self._codex_support = self.codex_capability()
                self._codex_support_checked = time.monotonic()
            provider['interaction'] = codex_interaction(
                provider['session_id'], transcript_source(path, provider['session_id']),
                self._codex_support, history_available=provider['history_available'])
        if not provider['history_available']:
            provider['history_note'] += ' No saved transcript is mapped to this coordinator session.'
        return provider

    def _helper_teams(self, run_id):
        """Read-only summary of helper-team runs recorded inside this run folder."""
        folder = self.run_path(run_id) / 'helper-teams'
        if not folder.is_dir():
            return []
        teams = []
        try:
            children = sorted((entry for entry in folder.iterdir() if entry.is_dir()),
                              key=lambda p: p.stat().st_mtime, reverse=True)[:20]
        except OSError:
            return []
        for entry in children:
            try:
                contained(folder, entry)
            except ValueError:
                continue
            status_data = plan_data = result_data = {}
            for name in ('status.json', 'plan.json', 'team-result.json'):
                path = entry / name
                if path.is_file():
                    try:
                        parsed = object_file(contained(entry, path), maximum=65536)
                    except (OSError, ValueError):
                        continue
                    if name == 'status.json':
                        status_data = parsed
                    elif name == 'plan.json':
                        plan_data = parsed
                    else:
                        result_data = parsed
            jobs = []
            for job in (result_data.get('jobs') or [])[:24]:
                if isinstance(job, dict):
                    jobs.append({
                        'stage': str(job.get('stage') or ''),
                        'worker': str(job.get('worker') or ''),
                        'job_id': str(job.get('job_id') or ''),
                        'requested_model': job.get('requested_model'),
                        'observed_model': job.get('observed_model'),
                    })
            response_text = result_data.get('response') if isinstance(result_data.get('response'), str) else ''
            teams.append({
                'plan': str(status_data.get('plan') or plan_data.get('id') or entry.name),
                'status': str(status_data.get('status') or ('awaiting_review' if result_data else 'planned')),
                'parent': str(plan_data.get('parent') or ''),
                'children_count': len(plan_data.get('children') or []) if isinstance(plan_data.get('children'), list) else 0,
                'selected_count': len(plan_data['selected_children']) if isinstance(plan_data.get('selected_children'), list) else None,
                'review_status': result_data.get('review_status'),
                'reason': str(status_data.get('reason') or '')[:300],
                'jobs': jobs,
                'response_preview': response_text[:400],
            })
        return teams

    def cli_updates(self, force=False):
        """Cached zero-model-call worker CLI version status (omits host paths)."""
        with self._lock:
            if not force and self._cli_cache is not None and time.monotonic() - self._cli_checked < 120:
                return dict(self._cli_cache)
        import cli_updates as updates_mod
        raw = updates_mod.status(root=self.root)
        cleaned = {}
        for name, info in (raw.get('clis') or {}).items():
            if not isinstance(info, dict):
                continue
            cleaned[name] = {
                'installed': bool(info.get('installed')),
                'version': info.get('version'),
                'verified_version': info.get('verified_version'),
                'state': info.get('state', 'unknown'),
                'action': info.get('action', ''),
            }
        result = {'clis': cleaned, 'checked_at': now(), 'model_calls': 0}
        with self._lock:
            self._cli_cache = result
            self._cli_checked = time.monotonic()
        return dict(result)

    def detail(self, run_id):
        path = self.run_path(run_id)
        state, manifest = self._read_state(path)
        from task_activity import snapshot
        summary = self.summary(state, manifest, path=path)
        provider = self._provider_store(state).provider(state)
        # "Lead last active" is the newest saved sign of lead work, never the viewer's poll time.
        signs = [(t, source) for t, source in ((parse_time(state.get('checkpoint_at')), 'checkpoint'),
                                               (parse_time(provider.get('history_updated_at')), 'conversation')) if t]
        at, source = max(signs) if signs else (None, None)
        return dict(summary, checkpoint=state['checkpoint'], provider=provider,
                    lead_activity={'at': at.isoformat() if at else None, 'source': source},
                    activity=snapshot(self.root, run_id, home=self.home),
                    helper_teams=self._helper_teams(run_id))

    def history(self, run_id, before=None):
        state, _ = self.state(run_id)
        store = self._provider_store(state)
        provider = store.provider(state)
        path = store._transcript(provider)
        if not path:
            return {'available': False, 'messages': [], 'before': None, 'has_more': False,
                    'notice': provider['history_note'], 'revision': ''}
        return history_page(path, provider['format'], before)

    def readiness(self):
        """Per-bot readiness from the last saved usage status; reads only, never refreshes usage."""
        from usage_report import readiness
        path = contained(self.root / 'runtime', self.root / 'runtime' / 'usage-status.json')
        try:
            report = object_file(path)
        except FileNotFoundError:
            return {'available': False, 'model_calls': 0,
                    'reason': 'No usage reading has been saved yet. Open Usage, or turn on background usage checks.'}
        except (OSError, ValueError):
            return {'available': False, 'model_calls': 0,
                    'reason': 'The saved usage reading could not be read. Open Usage to regenerate it.'}
        try:
            value = readiness(report, self.clock())
        except (KeyError, TypeError, ValueError, AttributeError):
            return {'available': False, 'model_calls': 0,
                    'reason': 'The saved usage reading has an unexpected format. Open Usage to regenerate it.'}
        return dict(value, available=True, model_calls=0)

    def bind(self, run_id, provider, session_id):
        if provider != 'codex' or not isinstance(session_id, str) or not UUID.fullmatch(session_id):
            raise ValueError('Bind requires an exact Codex conversation UUID.')
        coordinator = Coordinator(self.run_path(run_id))
        with file_lock(coordinator.lock):
            state = coordinator.read()
            if state['owner'] not in ('astra', 'sol') or state['status'] != 'active':
                raise ValueError('Only an active ASTRA or Sol coordinator can be bound to Codex history.')
            if not self._transcript({'format': 'codex', 'session_id': session_id}):
                raise ValueError('The exact saved Codex conversation was not found.')
            value = {'owner': state['owner'], 'session': state['session'], 'provider': provider,
                     'session_id': session_id, 'bound_at': now()}
            write_json(contained(coordinator.run, coordinator.run / 'viewer-session.json'), value)
            return {'ok': True, 'model_calls': 0}

    def attach(self, request):
        from dispatch_worker import worker_environment
        if not isinstance(request, dict) or set(request) != {'run', 'session', 'generation', 'background_id'}:
            raise ValueError('Select the current coordinator before opening its console.')
        coordinator = Coordinator(self.run_path(request['run']))
        # The same lock protects a lead claim, so a stale tab cannot open the wrong lead.
        with file_lock(coordinator.lock):
            state = coordinator.read()
            provider = self._provider_store(state).provider(state, force=True)
            if (request['session'] != state['session'] or type(request['generation']) is not int
                    or request['generation'] != state['generation']
                    or request['background_id'] != provider.get('background_id') or not provider['can_attach']):
                raise ValueError('The coordinator changed or its console is unavailable. Refresh before opening it.')
            identifier = provider['background_id']
            with self._lock:
                if time.monotonic() - self._opened.get(identifier, -100) < 3:
                    return {'ok': True, 'status': 'already opened'}
                outcome = self.opener(CLAUDE, identifier, coordinator.workspace, worker_environment())
                if outcome != 'opened':
                    raise ValueError('An interactive console could not be opened on this platform.')
                self._opened[identifier] = time.monotonic()
            return {'ok': True, 'status': 'opened'}

    def interact(self, request):
        """Open only the exact provider conversation displayed in a current tab."""
        from dispatch_worker import worker_environment
        fields = {'run', 'session', 'generation', 'kind', 'session_id', 'background_id'}
        if not isinstance(request, dict) or set(request) != fields:
            raise ValueError('Select the current coordinator before opening its conversation.')
        coordinator = Coordinator(self.run_path(request['run']))
        if request['kind'] == 'antigravity_lead':
            from antigravity_lead import open_active
            state = coordinator.read()
            if (state['owner'] not in ('neon', 'carbon') or request['background_id'] is not None
                    or request['session_id'] != request['session'] or type(request['generation']) is not int):
                raise ValueError('Select the current Antigravity lead.')
            launched = open_active(coordinator.run, (state['owner'], request['session'], request['generation']))
            return {'ok': True, 'status': launched['status'], 'kind': request['kind'], 'model': launched['model']}
        with file_lock(coordinator.lock):
            state = coordinator.read()
            if (request['session'] != state['session'] or type(request['generation']) is not int
                    or request['generation'] != state['generation']):
                raise ValueError('The coordinator changed. Refresh before opening its conversation.')
            store = self._provider_store(state)
            provider = store.provider(state, force=True)
            interaction = provider['interaction']
            if not interaction['available']:
                raise ValueError(interaction['reason'])
            if any(request[field] != interaction[field] for field in ('kind', 'session_id', 'background_id')):
                raise ValueError('The selected conversation changed. Refresh before opening it.')
            key = interaction['kind'] + ':' + interaction['session_id']
            with self._lock:
                if time.monotonic() - self._opened.get(key, -100) < 3:
                    return {'ok': True, 'status': 'already opened', 'kind': interaction['kind'], 'model_calls': 0}
                if interaction['kind'] == 'codex_conversation':
                    outcome = self.codex_opener(interaction['session_id'], store._codex_support)
                elif interaction['kind'] == 'claude_console':
                    outcome = self.opener(CLAUDE, interaction['background_id'], coordinator.workspace, worker_environment())
                else:
                    raise ValueError('This provider does not support a verified interaction action.')
                if outcome != 'opened':
                    raise ValueError('The selected conversation could not be opened on this platform.')
                self._opened[key] = time.monotonic()
            return {'ok': True, 'status': 'opened', 'kind': interaction['kind'], 'model_calls': 0}


class ViewerServer(DashboardServer):
    def __init__(self, root, port=0, store=None, *, voice_path=None):
        super().__init__(root, port)
        self.RequestHandlerClass = ViewerHandler
        self.viewer_token = self.brain_token
        self.page_id = 'viewer'
        self.store = store or ViewerStore(root)
        from run_operations import RunOperations
        self.operations = RunOperations(self.root, voice_path=voice_path,
                                        run_locations=getattr(self.store, 'run_locations', None))


class ViewerHandler(DashboardHandler):
    server_version = 'OrchestratorViewer/1'

    def _gate(self, mutation=False):
        if len(self.path) > 2048 or not self.path.startswith('/') or self.path.startswith('//') or '#' in self.path:
            self._error(400, 'Invalid request address.'); return False
        if self.headers.get_all('Host', []) != [self.server.origin.removeprefix('http://')]:
            self._error(403, 'Use the loopback address from the viewer launcher.'); return False
        origins = self.headers.get_all('Origin', [])
        if (origins and origins != [self.server.origin]) or (mutation and origins != [self.server.origin]):
            self._error(403, 'This request must come from the viewer.'); return False
        if (self.headers.get('Sec-Fetch-Site') not in (None, 'none', 'same-origin')
                and not self._same_site_page_navigation()):
            self._error(403, 'This request must come from the viewer.'); return False
        if self.path.startswith('/api/'):
            tokens = self.headers.get_all('X-Viewer-Token', []) + self.headers.get_all('X-Brain-Token', [])
            if len(tokens) != 1 or not hmac.compare_digest(tokens[0].encode(), self.server.viewer_token.encode()):
                self._error(403, 'Reload the viewer to reconnect securely.'); return False
        return True

    def _viewer_error(self, error):
        if isinstance(error, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return super()._handle_error(error)
        if isinstance(error, ValueError):
            self._error(400, str(error))
        else:
            self._error(500, 'Saved session data could not be read. Refresh or inspect the original application.')

    def do_GET(self):
        route = self.path.partition('?')[0]
        if (route in ('/memory', '/skills', '/jev', '/api/status', '/api/snapshot', '/api/graph',
                      '/api/memories', '/api/changes', '/api/usage', '/api/use', '/api/usefulness', '/api/suggestions',
                      '/api/source-check', '/api/source-tasks', '/api/inbox', '/api/curator', '/api/tasks')
                or route.startswith(('/api/memories/', '/api/skills/', '/api/jev/', '/api/inbox/', '/api/tasks/'))):
            return super().do_GET()
        if not self._gate(): return
        address = urlsplit(self.path)
        try:
            if self._workspace_page(address):
                return
            if address.path == '/system-map' and not address.query:
                return self._system_map()
            if address.path == '/':
                from brain_dashboard import with_lead
                from coordinator_viewer_page import PAGE
                return self._reply(200, with_lead(PAGE).replace('__TOKEN__', self.server.viewer_token).replace('__NONCE__', self.server.nonce), 'text/html; charset=utf-8')
            if address.path == '/experiments':
                from brain_dashboard import with_lead
                from experiment_page import PAGE
                return self._reply(200, with_lead(PAGE).replace('__TOKEN__', self.server.viewer_token).replace('__NONCE__', self.server.nonce), 'text/html; charset=utf-8')
            if address.path == '/health':
                return self._reply(200, {'service': SERVICE, 'version': 1, 'instance_id': self.server.instance_id})
            if address.path == '/favicon.ico':
                return self._reply(204, '', 'image/svg+xml')
            if address.path in ('/api/experiments', '/api/experiment', '/api/experiment-output'):
                from experiment_view import ExperimentStore
                params = parse_qs(address.query, max_num_fields=3, keep_blank_values=True)
                allowed = set() if address.path == '/api/experiments' else {'run','condition'} | ({'item'} if address.path.endswith('-output') else set())
                if set(params) != allowed or any(len(value)!=1 for value in params.values()):
                    raise ValueError('Choose one experiment condition and output.')
                store = ExperimentStore(self.server.root)
                if not allowed: value = store.listing()
                elif 'item' in allowed: value = store.output(params['run'][0],params['condition'][0],params['item'][0])
                else: value = store.detail(params['run'][0],params['condition'][0])
                return self._reply(200,value)
            if address.path == '/api/lead' and not address.query:
                from lead_selection import describe
                return self._reply(200, describe())
            if address.path == '/api/automatic-startup' and not address.query:
                from automatic_startup import describe
                return self._reply(200, describe())
            if address.path == '/api/routing/policy' and not address.query:
                from adaptive_routing import describe_policy
                return self._reply(200, describe_policy(self.server.root))
            if address.path == '/api/team-mix':
                import team_mix
                params = parse_qs(address.query, max_num_fields=1, keep_blank_values=True)
                if set(params) - {'run'} or any(len(value) != 1 for value in params.values()):
                    raise ValueError('Choose the default for new runs or one exact run.')
                run_dir = self.server.store.run_path(params['run'][0]) if 'run' in params else None
                return self._reply(200, team_mix.describe(run_dir))
            if address.path == '/api/readiness' and not address.query:
                return self._reply(200, self.server.store.readiness())
            if address.path == '/api/cli-updates':
                params = parse_qs(address.query, max_num_fields=1, keep_blank_values=True)
                if set(params) - {'refresh'} or any(len(v) != 1 for v in params.values()):
                    raise ValueError('Invalid CLI update query.')
                refresh_val = params.get('refresh', ['0'])[0]
                if refresh_val not in ('0', '1'):
                    raise ValueError('Invalid CLI update refresh option.')
                return self._reply(200, self.server.store.cli_updates(force=refresh_val == '1'))
            if address.path == '/api/operator':
                params = parse_qs(address.query, max_num_fields=1, keep_blank_values=True)
                if set(params) != {'run'} or len(params['run']) != 1:
                    raise ValueError('Choose one exact run for operator tools')
                return self._reply(200, self.server.operations.detail(params['run'][0]))
            if address.path not in ('/api/runs', '/api/run', '/api/history', '/api/usage-monitor'):
                return self._error(404, 'This page is not available.')
            params = parse_qs(address.query, max_num_fields=3)
            allowed = {'run', 'before'} if address.path == '/api/history' else {'run'} if address.path == '/api/run' else set()
            if set(params) - allowed or any(len(v) != 1 for v in params.values()):
                raise ValueError('Invalid run or history selection.')
            if address.path == '/api/usage-monitor':
                value = monitor_status()
            elif address.path == '/api/runs':
                value = self.server.store.runs()
            elif address.path == '/api/run':
                value = self.server.store.detail(params.get('run', [''])[0])
            else:
                value = self.server.store.history(params.get('run', [''])[0], params.get('before', [None])[0])
            self._reply(200, value)
        except Exception as error:
            self._viewer_error(error)

    def _workspace_page(self, address):
        if address.path not in ('/usage', '/contributions'):
            return super()._workspace_page(address)
        self._scope_params(address)
        root = self.server.root
        if address.path == '/usage':
            from usage_guard import Guard
            from usage_report import render_usage
            from task_panel import render
            page = render_usage(Guard(root / 'runtime').status()).replace('</html>', render() + '</html>')
        else:
            from project_visuals import ProjectLibrary
            library = ProjectLibrary(root, root / 'runtime')
            page = library.page(library.collect(), Path(__file__).with_name('assets') / 'project-map.html')
        from workspace_navigation import decorate_report
        from system_map import content_security_policy
        page = decorate_report(page, root, address.path[1:], served_by='viewer', origin=self.server.origin)
        policy = content_security_policy(page).replace('script-src ', "script-src 'self' ", 1)
        self._reply(200, page, 'text/html; charset=utf-8', csp=policy)
        return True

    def _team_mix(self, body):
        """Retune the default for new runs or one run; the sliders' only write path."""
        import team_mix
        if not isinstance(body, dict) or set(body) - {'scope', 'run', 'shares', 'preset', 'tolerance', 'tiers'}:
            raise ValueError('Team mix changes must be an object with only supported keys.')
        scope = body.get('scope')
        if scope not in ('global', 'run'):
            raise ValueError('Choose new runs or the selected run.')
        if (scope == 'run') != ('run' in body):
            raise ValueError('Only the selected-run scope names a run.')
        for key, size in (('shares', 4), ('tiers', 4)):
            if key in body and (not isinstance(body[key], dict) or len(body[key]) != size):
                raise ValueError(f'{key.title()} must name all four families.')
        if 'tolerance' in body and type(body['tolerance']) is not int:
            raise ValueError('Tolerance must be a whole number of points.')
        updates = {key: body[key] for key in ('shares', 'preset', 'tolerance', 'tiers') if key in body}
        if updates.get('preset') is not None:
            # A preset fixes the shares; team_mix rejects a mismatching pair.
            updates.pop('shares', None)
        if scope == 'run':
            run_dir = self.server.store.run_path(body['run'])
            if updates:
                team_mix.retune_run(run_dir, source='viewer', **updates)
            return team_mix.describe(run_dir)
        if updates:
            team_mix.update_global(source='viewer', **updates)
        return team_mix.describe()

    def do_POST(self):
        if (self.path in ('/api/search', '/api/memories', '/api/approve', '/api/forget',
                          '/api/supersede', '/api/relate', '/api/links', '/api/feedback', '/api/usefulness', '/api/suggestions',
                          '/api/jev/workflow', '/api/context',
                          '/api/inbox/scan-codex', '/api/inbox/accept', '/api/inbox/reject')
                or self.path.startswith('/api/skills/')):
            return super().do_POST()
        if not self._gate(mutation=True): return
        if self.path not in ('/api/attach', '/api/interact', '/api/usage-monitor', '/api/automatic-startup',
                             '/api/lead', '/api/team-mix', '/api/checklist', '/api/task-review',
                             '/api/voice-attach', '/api/routing/policy', '/api/routing/preview'):
            return self._error(404, 'This action is not available.')
        try:
            body = self._body()
            if body is not None:
                if self.path in ('/api/checklist','/api/task-review','/api/voice-attach'):
                    if not isinstance(body, dict):
                        raise ValueError('Operator action must be an object')
                    operations = self.server.operations
                    action = {'/api/checklist':operations.save_checklist, '/api/task-review':operations.review_task,
                              '/api/voice-attach':operations.attach_voice}[self.path]
                    value = action(body)
                elif self.path == '/api/usage-monitor':
                    if not isinstance(body, dict) or set(body) != {'enabled'} or type(body['enabled']) is not bool:
                        raise ValueError('Choose On or Off for the usage monitor.')
                    value = set_monitor_enabled(body['enabled'])
                elif self.path == '/api/automatic-startup':
                    if not isinstance(body, dict) or set(body) != {'enabled'} or type(body['enabled']) is not bool:
                        raise ValueError('Choose On or Off for automatic orchestration.')
                    from automatic_startup import set_enabled
                    value = set_enabled(body['enabled'])
                elif self.path == '/api/lead':
                    from lead_selection import LEADS, select_lead
                    if (not isinstance(body, dict) or set(body) not in ({'lead'}, {'lead', 'model'})
                            or not isinstance(body['lead'], str) or body['lead'] not in LEADS
                            or not isinstance(body.get('model', ''), str)):
                        raise ValueError('Choose a registered lead orchestrator.')
                    value = select_lead(body.pop('lead'), **body)
                elif self.path == '/api/team-mix':
                    value = self._team_mix(body)
                elif self.path == '/api/routing/policy':
                    from adaptive_routing import set_policy
                    if not isinstance(body, dict):
                        raise ValueError('Routing policy must be an object')
                    value = set_policy(self.server.root, body)
                elif self.path == '/api/routing/preview':
                    from adaptive_routing import preview
                    if not isinstance(body, dict) or set(body) - {'objective', 'profile', 'run'}:
                        raise ValueError('Choose a task description and optional profile and run')
                    run_dir = self.server.store.run_path(body['run']) if 'run' in body else None
                    value = preview(self.server.root, body.get('objective'),
                                    profile=body.get('profile'), run_dir=run_dir)
                elif self.path == '/api/interact':
                    value = self.server.store.interact(body)
                else:
                    value = self.server.store.attach(body)
                self._reply(200, value)
        except Exception as error:
            self._viewer_error(error)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--state-file', type=Path)
    parser.add_argument('--open-memory', action='store_true')
    args = parser.parse_args(argv)
    state_file = contained(args.root / 'runtime', args.state_file) if args.state_file else None
    return serve_workspace(args.root, args.port, state_file, args.open_memory)


def serve_workspace(root, port, state_file=None, open_memory=False):
    with ViewerServer(root, port) as server:
        state = {'service': SERVICE, 'version': 1, 'pid': os.getpid(), 'origin': server.origin, 'instance_id': server.instance_id}
        if state_file:
            state_file.parent.mkdir(parents=True, exist_ok=True)
            write_json(state_file, state)
        from workspace_navigation import write_navigation_script
        try:
            write_navigation_script(server.root, server.page_id, server.origin)
        except OSError:
            print('Saved report links could not be refreshed; live dashboard navigation remains available.', flush=True)
        if open_memory:
            import webbrowser
            webbrowser.open(server.origin + '/memory')
        print('Orchestrator viewer: ' + server.origin + '/', flush=True)
        try:
            server.serve_forever(poll_interval=.2)
        except KeyboardInterrupt:
            pass
        finally:
            if state_file:
                try:
                    if object_file(state_file).get('instance_id') == server.instance_id:
                        state_file.unlink(missing_ok=True)
                except (OSError, ValueError):
                    pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
