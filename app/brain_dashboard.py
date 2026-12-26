"""A dependency-free loopback dashboard for shared orchestrator memory."""
from __future__ import annotations

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
from threading import BoundedSemaphore
import webbrowser
from urllib.parse import parse_qs, urlsplit

if __package__:
    from .request_body import discard_rejected_body
else:
    from request_body import discard_rejected_body

MAX_REQUEST_BYTES = 65536
# A dashboard search stops starting Jev ranking batches after this many seconds;
# the page waits SEARCH_TIMEOUT_MS (longer, so a bounded search can still answer).
DASHBOARD_JEV_SECONDS = 40
# Match BrainStore's own limits so API clients get the dashboard's error, not a later store error.
NAME_LIMIT = 100
NOTE_LIMIT = 1000


def _store(root):
    from brain_store import BrainStore
    return BrainStore(root=root)


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, root, port=0, store_factory=None):
        self.root = Path(root).resolve()
        self.store_factory = store_factory or _store
        self.brain_token = secrets.token_urlsafe(32)
        self.instance_id = secrets.token_hex(16)
        self.nonce = secrets.token_urlsafe(24)
        self.request_slots = BoundedSemaphore(8)
        self.jev_slots = BoundedSemaphore(2)
        super().__init__(('127.0.0.1', port), DashboardHandler)
        self.origin = 'http://127.0.0.1:' + str(self.server_address[1])
        self.page_id = 'brain'
        self.service_cache = {}
        self.discovery = None

    def service_actions(self):
        # Optional background work stays off the HTTP loop and outside requests.
        if self.discovery is None:
            from brain_discovery import Discovery
            self.discovery = Discovery(self.root)
        self.discovery.tick()

    def server_close(self):
        if getattr(self, 'discovery', None):
            self.discovery.stop()
        super().server_close()

    def process_request(self, request, client_address):
        if not self.request_slots.acquire(blocking=False):
            try:
                # Drain the unread request first: closing a socket with inbound bytes
                # pending makes Windows reset it, and the client never sees the 503.
                request.settimeout(0.5)
                try:
                    request.recv(MAX_REQUEST_BYTES)
                except OSError:
                    pass
                body=b'{"error":"The dashboard is busy. Wait a moment and retry."}'
                request.sendall(b'HTTP/1.0 503 Service Unavailable\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.request_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.request_slots.release()


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = 'MemoryDashboard/1'
    sys_version = ''

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, format, *args):
        # Never retain request addresses, search text or tokens in access logs.
        pass

    def _reply(self, status, payload, content_type='application/json; charset=utf-8', *, csp=None):
        body = (json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
                if content_type.startswith('application/json') else payload.encode('utf-8'))
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', csp or
                         "default-src 'none'; script-src 'nonce-" + self.server.nonce +
                         "'; style-src 'nonce-" + self.server.nonce +
                         "'; connect-src 'self'; img-src data:; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _system_map(self):
        from system_map import render_map, content_security_policy
        from workspace_navigation import decorate_report
        page = decorate_report(render_map(self.server.root), self.server.root, 'system-map',
                               served_by=self.server.page_id, origin=self.server.origin)
        csp = content_security_policy(page).replace('script-src ', "script-src 'self' ", 1)
        return self._reply(200, page, 'text/html; charset=utf-8', csp=csp)

    def _scope_params(self, address):
        params = parse_qs(address.query, max_num_fields=2, keep_blank_values=True)
        from local_services import RUN_NAME
        if (set(params) - {'project', 'run'} or any(len(v) != 1 for v in params.values())
                or len(params.get('project', [''])[0]) > 160
                or (params.get('run', [''])[0] and not RUN_NAME.fullmatch(params['run'][0]))):
            raise ValueError('Invalid project or run selection.')
        return params

    def _tasks_params(self, address):
        params = parse_qs(address.query, max_num_fields=4, keep_blank_values=True)
        from local_services import RUN_NAME
        if (set(params) - {'project', 'run', 'page', 'all'} or any(len(v) != 1 for v in params.values())
                or len(params.get('project', [''])[0]) > 160
                or (params.get('run', [''])[0] and not RUN_NAME.fullmatch(params['run'][0]))):
            raise ValueError('Invalid project, run, or page selection.')
        page = self._cursor(params.get('page', ['1'])[0])
        if not 1 <= page <= 1000:
            raise ValueError('Page must be between 1 and 1000.')
        show_all = params.get('all', ['0'])[0]
        if show_all not in ('0', '1'):
            raise ValueError('Invalid all-tasks option.')
        return params, page, show_all == '1'

    def _tasks_page(self, params=None, *, page=1, show_all=False):
        """Render the task inbox from the saved task store at request time; reading changes nothing."""
        from system_map import content_security_policy
        from task_inbox import render_page
        from workspace_navigation import decorate_report
        root = self.server.root
        selection = {'scope': {'project': params.get('project', [''])[0],
                              'run_id': params.get('run', [''])[0]}} if (params and (params.get('project') or params.get('run'))) else {}
        page_html = render_page(root / 'runs' / 'tasks', root / 'runtime' / 'workspaces',
                                live=True, page=page, page_size=None if show_all else 60, **selection)
        page_html = decorate_report(page_html, root, 'tasks', served_by=self.server.page_id, origin=self.server.origin)
        csp = content_security_policy(page_html).replace('script-src ', "script-src 'self' ", 1)
        return self._reply(200, page_html, 'text/html; charset=utf-8', csp=csp)

    def _workspace_page(self, address):
        """Serve only the two fixed report snapshots and their local navigation."""
        from workspace_navigation import LIVE_ROUTES, REPORT_ROUTES, navigation_script
        if address.path == '/workspace-navigation.js' and not address.query:
            self._reply(200, navigation_script(self.server.root, self.server.page_id,
                                               self.server.origin), 'text/javascript; charset=utf-8')
            return True
        if address.path in LIVE_ROUTES:
            params, page, show_all = self._tasks_params(address)
            self._tasks_page(params, page=page, show_all=show_all)
            return True
        if address.path not in REPORT_ROUTES:
            return False
        self._scope_params(address)
        runtime = (self.server.root / 'runtime').resolve()
        path = runtime / REPORT_ROUTES[address.path]
        if path.resolve().parent != runtime:
            raise ValueError('This report is not available in this workspace.')
        try:
            with path.open('rb') as stream:
                raw = stream.read(8 * 1024 * 1024 + 1)
            if len(raw) > 8 * 1024 * 1024:
                raise ValueError('This report exceeds the page size limit.')
            # HTML parsing normalizes line endings before CSP hashes are checked.
            page = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
        except FileNotFoundError:
            self._reply(404, '<!doctype html><meta name="color-scheme" content="light dark"><title>Report unavailable</title>'
                        '<h1>This report has not been generated yet.</h1>'
                        '<p>Open the Orchestrator viewer and choose Usage or More &rarr; Contributions to generate the report.</p>'
                        '<p><a href="/">Return to the dashboard</a></p>', 'text/html; charset=utf-8')
            return True
        from system_map import content_security_policy
        csp = content_security_policy(page).replace('script-src ', "script-src 'self' ", 1)
        self._reply(200, page, 'text/html; charset=utf-8', csp=csp)
        return True

    def _error(self, status, message):
        discard_rejected_body(self, MAX_REQUEST_BYTES)
        self._reply(status, {'error': message})

    def _same_site_page_navigation(self):
        # Sibling ports and standalone file reports may navigate to a UI page.
        # SOP protects the token-bearing document. API reads, frames, scripts
        # and writes never receive this top-level-navigation exception.
        return (self.command == 'GET' and urlsplit(self.path).path in
                ('/', '/memory', '/usage', '/tasks', '/contributions', '/system-map', '/jev', '/skills', '/experiments')
                and self.headers.get_all('Sec-Fetch-Site', []) in (['same-site'], ['cross-site'])
                and self.headers.get_all('Sec-Fetch-Mode', []) == ['navigate']
                and self.headers.get_all('Sec-Fetch-Dest', []) == ['document'])

    def _gate(self, mutation=False):
        if len(self.path) > 2048:
            self._error(414, 'Request address is too long.')
            return False
        if not self.path.startswith('/') or self.path.startswith('//') or '#' in self.path:
            self._error(400, 'Invalid request address.')
            return False
        hosts = self.headers.get_all('Host', [])
        if hosts != [self.server.origin.removeprefix('http://')]:
            self._error(403, 'Open the dashboard using the 127.0.0.1 address from its launcher.')
            return False
        origins = self.headers.get_all('Origin', [])
        if (origins and origins != [self.server.origin]) or (mutation and origins != [self.server.origin]):
            self._error(403, 'This request must come from the dashboard.')
            return False
        if (self.headers.get('Sec-Fetch-Site') not in (None, 'none', 'same-origin')
                and not self._same_site_page_navigation()):
            self._error(403, 'This request must come from the dashboard.')
            return False
        if self.path.startswith('/api/'):
            tokens = self.headers.get_all('X-Brain-Token', [])
            if len(tokens) != 1 or not hmac.compare_digest(tokens[0].encode('utf-8'), self.server.brain_token.encode('ascii')):
                self._error(403, 'Reload the dashboard to reconnect securely.')
                return False
        return True

    @staticmethod
    def _project(value):
        if not isinstance(value, str) or not value.strip() or len(value) > 160:
            raise ValueError('Choose a project first.')
        return value.strip()

    def _services(self, project=None, run=None):
        from local_services import links
        return {'current': self.server.page_id,
                'services': links(self.server.root, self.server.page_id, project, run, self.server.service_cache)}

    def _open_service(self, data):
        from local_services import ensure
        return ensure(self.server.root, self._text(data.get('target'), 'Page', 40))

    @staticmethod
    def _cursor(value):
        if not (value.isascii() and value.isdigit() and len(value) <= 12):
            raise ValueError('Invalid change cursor.')
        return int(value)

    @staticmethod
    def _text(value, name, maximum=500):
        if not isinstance(value, str) or not value.strip() or len(value) > maximum:
            raise ValueError(name + ' is required and must fit its character limit.')
        return value.strip()

    def _memory(self, store, memory_id, project):
        item = store.get(self._text(memory_id, 'Memory', 128))
        if item.get('user_id', 'local') != 'local' or item.get('project_id') != project:
            raise ValueError('That memory is not available in this project.')
        return item

    def _handle_error(self, error):
        if isinstance(error,(BrokenPipeError,ConnectionResetError,ConnectionAbortedError)):
            # Changing graph scope cancels an in-flight fetch. There is no
            # connected client to receive another response or error body.
            self.close_connection=True
            return
        if isinstance(error, (ValueError, KeyError, TypeError)):
            self._error(400, str(error) if isinstance(error, ValueError) else 'The request has missing or invalid fields.')
        elif error.__class__.__name__ == 'StorageLimitError':
            self._error(507, 'Storage is at its limit. Free eligible data before adding more memories.')
        else:
            self._error(500, 'The memory service could not complete this request. Try again or check its local status.')

    def do_GET(self):
        if not self._gate():
            return
        address = urlsplit(self.path)
        try:
            if self._workspace_page(address):
                return
            if address.path == '/skills' and address.query in (
                    '', 'pack=video', 'pack=modeling', 'pack=engineering'):
                from skill_pack_page import PAGE as skills_page
                from workspace_navigation import static_markup, THEME, STYLE
                page = skills_page.replace('__WORKSPACE_NAV__', static_markup('skills', 'brain', '__WORKSPACE_LEAD__'))
                page = page.replace('</head>', '<style nonce="__NONCE__">' + THEME + STYLE + '</style></head>')
                page = page.replace('</body>', '<script nonce="__NONCE__" src="/workspace-navigation.js" defer></script></body>')
                return self._reply(200, with_lead(page).replace('__NONCE__', self.server.nonce)
                    .replace('__TOKEN__', self.server.brain_token), 'text/html; charset=utf-8')
            if address.path.startswith('/api/skills/'):
                from skill_http import get
                return get(self, address)
            if address.path == '/system-map' and not address.query:
                return self._system_map()
            if address.path == '/jev' and not address.query:
                from jev_workflow_page import PAGE as workflow_page
                return self._reply(200, with_lead(workflow_page).replace('__NONCE__', self.server.nonce)
                    .replace('__TOKEN__', self.server.brain_token), 'text/html; charset=utf-8')
            if address.path in ('/', '/memory') and not address.query:
                return self._reply(200, with_lead(PAGE).replace('__RETRIEVAL_SCRIPT__', RETRIEVAL_SCRIPT).replace('__PERFORMANCE_SCRIPT__', PERFORMANCE_SCRIPT).replace('__GRAPH_SCRIPT__', GRAPH_SCRIPT).replace('__GRAPH_PANEL_SCRIPT__', GRAPH_PANEL_SCRIPT).replace('__NONCE__', self.server.nonce)
                                   .replace('__TOKEN__', self.server.brain_token), 'text/html; charset=utf-8')
            if address.path == '/health' and not address.query:
                return self._reply(200, {'service': 'orchestrator-brain-dashboard', 'version': 1,
                                         'instance_id': self.server.instance_id})
            if address.path == '/favicon.ico':
                return self._reply(204, '', 'image/svg+xml')
            if address.path not in ('/api/status', '/api/snapshot', '/api/graph', '/api/suggestions', '/api/memories', '/api/changes', '/api/services', '/api/usage', '/api/use', '/api/usefulness', '/api/jev/workflows', '/api/source-check', '/api/source-tasks', '/api/inbox', '/api/curator', '/api/tasks') and not address.path.startswith(('/api/memories/', '/api/inbox/', '/api/tasks/')):
                return self._error(404, 'This page is not available.')
            params = parse_qs(address.query, max_num_fields=8, keep_blank_values=True)
            allowed_params = {'/api/memories': {'project_id', 'status'}, '/api/changes': {'project_id', 'after'},
                              '/api/services': {'project_id', 'run'},
                              '/api/usefulness': {'project_id', 'trace_id', 'job_id'},
                              '/api/suggestions': {'project_id', 'page', 'filter'},
                              '/api/use': {'project_id', 'job_id'}, '/api/graph': {'project_id','limit'},
                              '/api/source-check': {'project_id', 'memory_id'},
                              '/api/inbox': {'project_id', 'status'},
                              '/api/curator': {'project_id', 'stale_days', 'pending_days'},
                              '/api/tasks': {'page', 'limit', 'group', 'worker', 'q', 'project', 'run'}}.get(
                                  address.path, set() if address.path.startswith(('/api/inbox/', '/api/tasks/')) else {'project_id'})
            if set(params) - allowed_params or any(len(v) != 1 for v in params.values()):
                raise ValueError('Invalid project selection.')
            if address.path == '/api/tasks':
                from task_inbox import query_tasks
                page = self._cursor(params.get('page', ['1'])[0])
                limit = self._cursor(params.get('limit', ['50'])[0])
                q = params.get('q', [''])[0]
                if len(q) > 200:
                    raise ValueError('Search text is too long.')
                return self._reply(200, query_tasks(
                    self.server.root / 'runs' / 'tasks', self.server.root / 'runtime' / 'workspaces',
                    page=page, limit=limit, group=params.get('group', [''])[0],
                    worker=params.get('worker', [''])[0], q=q,
                    project=params.get('project', [''])[0], run_id=params.get('run', [''])[0]))
            if address.path.startswith('/api/tasks/'):
                from task_inbox import get_task_detail
                return self._reply(200, get_task_detail(
                    self.server.root / 'runs' / 'tasks', self.server.root / 'runtime' / 'workspaces',
                    address.path.removeprefix('/api/tasks/')))
            if address.path == '/api/inbox':
                from brain_session_inbox import Inbox
                status_filter = params.get('status', ['pending'])[0]
                if status_filter not in ('pending', 'accepted', 'all'):
                    raise ValueError('Inbox status must be pending, accepted, or all.')
                project_filter = self._project(params['project_id'][0]) if 'project_id' in params and params['project_id'][0].strip() else None
                inbox = Inbox(self.server.root)
                candidates = inbox.listing(project_filter, None if status_filter == 'all' else status_filter)
                pending_total = len(inbox.listing(None, 'pending'))
                return self._reply(200, {'candidates': candidates, 'pending_total': pending_total, 'model_calls': 0})
            if address.path.startswith('/api/inbox/'):
                from brain_session_inbox import Inbox
                record = dict(Inbox(self.server.root).show(address.path.removeprefix('/api/inbox/')))
                record.pop('cwd', None)
                return self._reply(200, record)
            if address.path == '/api/services':
                project = params.get('project_id', [None])[0]
                run = params.get('run', [None])[0]
                from local_services import RUN_NAME
                if run and not RUN_NAME.fullmatch(run):
                    raise ValueError('Invalid run selection.')
                return self._reply(200, self._services(self._project(project) if project else None, run))
            if address.path == '/api/usage':
                from project_memory_usage import project_summary
                project = self._project(params.get('project_id', [''])[0])
                return self._reply(200, project_summary(self.server.root, project))
            if address.path == '/api/jev/workflows':
                from jev_workflows import workflow_catalog
                from jev_openrouter import load_config
                project = self._project(params.get('project_id', [''])[0])
                config = load_config(self.server.root)
                enabled = (config.get('status') == 'ready' and config.get('key_present') is True
                           and project in config.get('authorized_projects', []))
                return self._reply(200, {'workflows': workflow_catalog(), 'configuration': {
                    'enabled': enabled, 'purposes': config.get('purposes', []) if enabled else [],
                    'cache_enabled': bool(config.get('cache_enabled'))}})
            if address.path == '/api/use':
                from memory_usage import review_evidence
                project = self._project(params.get('project_id', [''])[0])
                return self._reply(200, review_evidence(self.server.root, project,
                    params.get('job_id', [''])[0]))
            store = self.server.store_factory(self.server.root)
            if address.path == '/api/status':
                return self._reply(200, store.status())
            project = self._project(params.get('project_id', [''])[0])
            if address.path == '/api/suggestions':
                from brain_suggestions import suggestions
                page = int(params.get('page',['1'])[0])
                return self._reply(200, suggestions(store, project, page=page, category=params.get('filter',['all'])[0]))
            if address.path == '/api/usefulness':
                from brain_usefulness import choices, summary
                if 'trace_id' in params:
                    return self._reply(200, choices(store, project, params['trace_id'][0],
                                                    job_id=params.get('job_id', [None])[0]))
                if 'job_id' in params:
                    raise ValueError('Choose the task recall first.')
                return self._reply(200, summary(store, project))
            if address.path == '/api/source-check':
                from brain_review_tools import source_check
                return self._reply(200, source_check(store, project, params.get('memory_id', [''])[0]))
            if address.path == '/api/source-tasks':
                from brain_review_tools import source_tasks
                return self._reply(200, source_tasks(store, project))
            if address.path == '/api/curator':
                from brain_curator import report as curator_report
                stale_days = self._cursor(params.get('stale_days', ['30'])[0])
                pending_days = self._cursor(params.get('pending_days', ['14'])[0])
                if not 1 <= stale_days <= 365 or not 1 <= pending_days <= 365:
                    raise ValueError('Curator day thresholds must be between 1 and 365.')
                return self._reply(200, curator_report(
                    self.server.root, project, stale_days=stale_days, pending_days=pending_days,
                    store=store if hasattr(store, '_connection') else None))
            if address.path == '/api/graph':
                limit=self._cursor(params.get('limit',['3000'])[0])
                if not 1<=limit<=10000:raise ValueError('Choose a graph limit between 1 and 10000 memories.')
                return self._reply(200,store.graph(project_id=project,user_id='local',limit=limit))
            if address.path == '/api/memories':
                return self._reply(200, store.list_memories(project_id=project, user_id='local',
                    status=params.get('status', [None])[0], limit=200))
            if address.path == '/api/snapshot':
                return self._reply(200, store.snapshot(project_id=project, user_id='local'))
            if address.path == '/api/changes':
                # The page polls this; `head` lets it start from "now" and badge only later writes.
                return self._reply(200, store.changes(project_id=project, user_id='local',
                                                      after=self._cursor(params.get('after', ['0'])[0]), limit=50))
            return self._reply(200, self._memory(store, address.path.removeprefix('/api/memories/'), project))
        except Exception as error:
            self._handle_error(error)

    def _body(self):
        if self.headers.get('Transfer-Encoding'):
            raise ValueError('Chunked requests are not supported.')
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1:
            raise ValueError('Provide one request length.')
        try:
            length = int(lengths[0])
        except ValueError:
            raise ValueError('Invalid request length.') from None
        if length < 0 or length > MAX_REQUEST_BYTES:
            self._error(413, 'This request is too large. Keep memories concise.')
            return None
        if self.headers.get_content_type() != 'application/json':
            self._error(415, 'Send this request as JSON.')
            return None
        body = self.rfile.read(length)
        self._body_consumed = True
        if len(body) != length:
            raise ValueError('The request was incomplete.')
        try:
            def bad_constant(value):
                raise ValueError('Non-finite numbers are not supported.')
            data = json.loads(body.decode('utf-8'), parse_constant=bad_constant)
        except (UnicodeError, json.JSONDecodeError):
            raise ValueError('The request is not valid JSON.') from None
        if not isinstance(data, dict):
            raise ValueError('The request must be a JSON object.')
        if data.get('user_id', 'local') != 'local':
            raise ValueError('This dashboard only manages the local user.')
        return data

    def do_POST(self):
        if not self._gate(mutation=True):
            return
        if self.path not in ('/api/search', '/api/memories', '/api/approve', '/api/forget', '/api/supersede', '/api/relate', '/api/links', '/api/suggestions', '/api/open', '/api/feedback', '/api/usefulness', '/api/jev/workflow', '/api/context', '/api/inbox/scan-codex', '/api/inbox/accept', '/api/inbox/reject') and not self.path.startswith('/api/skills/'):
            return self._error(404, 'This action is not available.')
        try:
            data = self._body()
            if data is None:
                return
            if self.path.startswith('/api/skills/'):
                from skill_http import post
                return post(self, data)
            if self.path == '/api/open':
                return self._reply(200, self._open_service(data))
            if self.path == '/api/inbox/scan-codex':
                if set(data) - {'hours', 'user_id'}:
                    raise ValueError('Scan request contains unsupported fields.')
                hours = data.get('hours', 24)
                if type(hours) is not int or not 1 <= hours <= 168:
                    raise ValueError('Scan window must be between 1 and 168 hours.')
                from brain_session_inbox import scan_codex
                return self._reply(200, scan_codex(self.server.root, hours=hours))
            if self.path == '/api/inbox/accept':
                if set(data) - {'candidate_id', 'reviewer', 'note', 'project_id', 'title', 'user_id'}:
                    raise ValueError('Accept request contains unsupported fields.')
                from brain_session_inbox import Inbox
                target_project = self._project(data['project_id']) if data.get('project_id') else None
                title = self._text(data['title'], 'Title', 160) if data.get('title') else None
                result = Inbox(self.server.root).accept(
                    self._text(data.get('candidate_id'), 'Candidate', 32),
                    self._text(data.get('reviewer'), 'Reviewer', NAME_LIMIT),
                    self._text(data.get('note'), 'Review note', NOTE_LIMIT),
                    project_id=target_project, title=title, brain_factory=self.server.store_factory)
                return self._reply(200, result)
            if self.path == '/api/inbox/reject':
                if set(data) - {'candidate_id', 'reviewer', 'reason', 'user_id'}:
                    raise ValueError('Reject request contains unsupported fields.')
                from brain_session_inbox import Inbox
                result = Inbox(self.server.root).reject(
                    self._text(data.get('candidate_id'), 'Candidate', 32),
                    self._text(data.get('reviewer'), 'Reviewer', NAME_LIMIT),
                    self._text(data.get('reason'), 'Reason', NOTE_LIMIT))
                return self._reply(200, result)
            project = self._project(data.get('project_id'))
            if self.path == '/api/jev/workflow':
                if set(data) - {'project_id', 'workflow', 'payload', 'user_id'}:
                    raise ValueError('The workflow request contains unsupported fields.')
                if not self.server.jev_slots.acquire(blocking=False):
                    return self._error(503, 'Two Jev decisions are running. Wait for one to finish.')
                try:
                    from jev_workflows import run_workflow
                    return self._reply(200, run_workflow(self.server.root, project,
                        self._text(data.get('workflow'), 'Workflow', 40), data.get('payload')))
                finally:
                    self.server.jev_slots.release()
            if self.path == '/api/feedback':
                allowed = {'project_id', 'job_id', 'rating', 'reviewer', 'note', 'user_id',
                           'expected_source_sha256', 'expected_context_binding_sha256'}
                if set(data) - allowed:
                    raise ValueError('The feedback request contains unsupported fields.')
                from memory_usage import record_feedback
                from project_memory_usage import invalidate
                from task_store import TaskStore
                result = record_feedback(TaskStore(self.server.root / 'runs/tasks'),
                    self._text(data.get('job_id'), 'Task', 32), data.get('rating'),
                    data.get('reviewer'), data.get('note'),
                    expected_project_id=project, expected_user_id='local',
                    expected_source_sha256=data.get('expected_source_sha256'),
                    expected_context_binding_sha256=data.get('expected_context_binding_sha256'))
                invalidate(self.server.root, project)
                return self._reply(200, result)
            store = self.server.store_factory(self.server.root)
            if self.path == '/api/suggestions':
                from brain_suggestions import act, suggestions, checked_filter
                category = checked_filter(data.pop('filter','all'))
                page = data.pop('page',1)
                if type(page) is not int or not 1 <= page <= 1500:
                    raise ValueError('Select a valid page.')
                paid = data.get('action') == 'judge'
                if paid and not self.server.jev_slots.acquire(blocking=False):
                    return self._error(503, 'Two JEV requests are already running.')
                try:
                    message = act(store, project, data)
                    return self._reply(200, dict(suggestions(store, project, page=page, category=category), message=message))
                finally:
                    if paid:
                        self.server.jev_slots.release()
            if self.path == '/api/usefulness':
                from brain_usefulness import record
                allowed = {'project_id', 'user_id', 'trace_id', 'memory_id', 'job_id', 'outcome',
                           'note', 'minutes', 'expected_revision'}
                if set(data) - allowed:
                    raise ValueError('The usefulness review contains unsupported fields.')
                return self._reply(200, record(store, project, data.get('trace_id'), data.get('memory_id'),
                    outcome=data.get('outcome'), note=data.get('note'), minutes=data.get('minutes'),
                    job_id=data.get('job_id'), expected_revision=self._text(
                        data.get('expected_revision'), 'Review revision', 64)))
            if self.path == '/api/context':
                if set(data) - {'project_id', 'trace_id', 'memory_ids', 'user_id'}:
                    raise ValueError('The context selection contains unsupported fields.')
                from brain_review_tools import selected_context
                return self._reply(200, selected_context(store, project, data.get('trace_id'), data.get('memory_ids')))
            if self.path == '/api/links':
                allowed = {'project_id', 'memory_id', 'target_project_id', 'target_id',
                           'relation', 'actor', 'note', 'user_id', 'reuse'}
                if set(data) - allowed or data.get('reuse') is not True:
                    raise ValueError('Explicitly enable reuse of this selected memory in the destination project.')
                from brain_links import create_reference
                result = create_reference(store, project_id=project,
                    memory_id=self._text(data.get('memory_id'), 'Source memory', 128),
                    target_project_id=self._project(data.get('target_project_id')),
                    target_id=self._text(data.get('target_id'), 'Target memory', 128),
                    relation=self._text(data.get('relation'), 'Relationship', 50),
                    actor=self._text(data.get('actor'), 'Name', 100),
                    note=self._text(data.get('note'), 'Reuse review note', 1000), user_id='local')
                return self._reply(200, result)
            if self.path == '/api/search':
                from brain_recall_budget import resolve
                from brain_jev import time_budget
                budget = resolve(self._text(data.get('depth','balanced'),'Memory depth',20))
                query = self._text(data.get('query'), 'Search', 500)
                strategy = self._text(data.get('strategy','auto'),'Retrieval strategy',20)
                jev = data.get('jev', False)
                if not isinstance(jev, bool):
                    raise ValueError('Jev ranking choice must be true or false.')
                # Bound billed Jev ranking to what the page will still wait for.
                with time_budget(DASHBOARD_JEV_SECONDS):
                    result = store.search(query=query, project_id=project, user_id='local',
                                          depth=budget['depth'], limit=budget['limit'], max_chars=budget['max_chars'],
                                          strategy=strategy, jev=jev)
            elif self.path == '/api/memories':
                allowed = {'kind', 'title', 'content', 'source', 'tags', 'importance', 'episode', 'valid_from', 'valid_to'}
                payload = {key: value for key, value in data.items() if key in allowed}
                payload.update(project_id=project, user_id='local')
                result = store.propose(payload)
            else:
                item = self._memory(store, data.get('memory_id'), project)
                if self.path == '/api/approve':
                    result = store.approve(item['id'], self._text(data.get('reviewer'), 'Reviewer', NAME_LIMIT),
                                           self._text(data.get('note'), 'Review note', NOTE_LIMIT))
                elif self.path == '/api/forget':
                    result = store.forget(item['id'], self._text(data.get('actor'), 'Name', NAME_LIMIT),
                                          self._text(data.get('reason'), 'Reason', NOTE_LIMIT))
                elif self.path == '/api/supersede':
                    new = self._memory(store, data.get('new_id'), project)
                    result = store.supersede(item['id'], new['id'], self._text(data.get('actor'), 'Name', NAME_LIMIT),
                                             self._text(data.get('reason'), 'Reason', NOTE_LIMIT))
                else:
                    target = self._memory(store, data.get('target_id'), project)
                    result = store.relate(item['id'], target['id'], self._text(data.get('relation'), 'Relationship', 50),
                                          self._text(data.get('actor'), 'Name', NAME_LIMIT),
                                          valid_from=data.get('valid_from'), valid_to=data.get('valid_to'))
            self._reply(201 if self.path == '/api/memories' else 200, result)
        except Exception as error:
            self._handle_error(error)

    def _unsupported(self):
        if self._gate():
            self._error(405, 'This request method is not supported.')

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = do_TRACE = _unsupported


def with_lead(page):
    """Fill the navigation's read-only lead chip at request time."""
    from html import escape
    from workspace_navigation import lead_label
    return page.replace('__WORKSPACE_LEAD__', escape(lead_label() or 'see Orchestrator'))


def make_server(root, port=0, store_factory=None):
    """Create a loopback-only server without opening a browser or starting a thread."""
    return DashboardServer(root=root, port=port, store_factory=store_factory)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Open the local orchestrator memory dashboard.')
    parser.add_argument('--root', default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--open', action='store_true', dest='open_browser')
    parser.add_argument('--state-file', help='Local launcher state file; contains no authentication token.')
    args = parser.parse_args(argv)
    from coordinator_viewer import serve_workspace
    state_file = Path(args.state_file).resolve() if args.state_file else None
    return serve_workspace(args.root, args.port, state_file, args.open_browser)


from brain_retrieval_ui import SCRIPT as RETRIEVAL_SCRIPT
from brain_performance_ui import SCRIPT as PERFORMANCE_SCRIPT
from brain_graph_ui import SCRIPT as GRAPH_SCRIPT
from brain_suggestions_ui import STYLE as GRAPH_STYLE
from brain_graph_panel import SCRIPT as GRAPH_PANEL_SCRIPT
from brain_feature_ui import SCRIPT as FEATURE_SCRIPT
from brain_inbox_ui import SCRIPT as INBOX_UI_SCRIPT
from brain_usefulness_ui import SCRIPT as USEFULNESS_UI_SCRIPT, STYLE as USEFULNESS_STYLE
from workspace_navigation import MENU_SCRIPT, STYLE, THEME, static_markup

PAGE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="brain-token" content="__TOKEN__"><title>Memory · Orchestrator</title>
<style nonce="__NONCE__">
:root{--bg:var(--ws-bg);--panel:var(--ws-surface);--line:var(--ws-line);--text:var(--ws-text);--muted:var(--ws-muted);--blue:var(--ws-info);--mint:var(--ws-accent);--amber:var(--ws-warn);--red:var(--ws-bad);font:15px/1.5 var(--ws-font)}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text)}button,input,textarea,select{font:inherit;border:1px solid var(--line);border-radius:9px;background:var(--ws-surface-2);color:var(--text)}button{cursor:pointer;padding:9px 14px;transition:background .15s,border-color .15s}button:hover{background:var(--ws-chip);border-color:var(--ws-line-strong)}button:disabled{opacity:.45;cursor:not-allowed}button:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible,[tabindex]:focus-visible{outline:3px solid var(--blue);outline-offset:3px}button.primary{color:var(--ws-accent-ink);background:var(--mint);border-color:var(--mint);font-weight:700}button.danger{color:var(--red)}input,select,textarea{padding:10px 12px;width:100%}textarea{resize:vertical;min-height:110px}h1,h2,h3,p{margin-top:0}h1{font-size:30px;line-height:1.2;letter-spacing:-1px;margin-bottom:9px}h2{font-size:19px;margin-bottom:7px}h3{font-size:15px}small,.muted{color:var(--muted)}
.app{display:grid;grid-template-columns:224px minmax(0,1fr);min-height:100vh}
.sidebar{display:flex;flex-direction:column;gap:24px;position:sticky;top:0;height:100vh;overflow:auto;
  padding:24px 16px;border-right:1px solid var(--line);background:var(--panel)}
.brand{display:flex;align-items:center;gap:11px;font-weight:700;font-size:18px;line-height:1.25}
.brand small{display:block;font-size:12px;font-weight:450;margin-top:2px}
.logo{width:36px;height:36px;border-radius:10px;display:grid;place-items:center;color:var(--ws-accent-ink);background:var(--mint)}
.brand svg,.nav-symbol{width:19px;height:19px;flex:none;fill:none;stroke:currentColor;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
.brand svg{width:24px;height:24px}
.project-block label{display:block;font-weight:600;font-size:12px;color:var(--muted);margin:0 0 6px 3px}
#project{font-size:14px;font-weight:550;min-width:0;max-width:100%;padding:8px 9px}
.nav{display:grid;gap:4px}
.nav button{display:flex;gap:10px;align-items:center;text-align:left;border-color:transparent;background:transparent;
  padding:10px 11px;color:var(--muted);font-weight:500;font-size:14px}
.nav button:hover{color:var(--text);background:var(--ws-surface-2)}
.nav button[aria-current=page]{background:var(--ws-nav-current);color:var(--mint);font-weight:650}
.nav-short{display:none}
.main{min-width:0;padding:20px clamp(20px,2.3vw,38px) 38px;max-width:1570px;width:100%;margin:0 auto}
.topbar{display:flex;justify-content:space-between;align-items:center;gap:16px;margin:22px 0 18px}
.heading h1{margin-bottom:4px;letter-spacing:-.7px;font-size:28px}
.heading p{color:var(--muted);font-size:14px;margin:0}
.top-actions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px;flex:none}
.top-actions button{font-size:14px;white-space:nowrap}
#memory-connection{font-size:12px;margin:0}
#memory-connection::before{content:'';display:inline-block;width:7px;height:7px;background:var(--mint);border-radius:50%;margin-right:6px}
#memory-connection.offline::before{background:var(--red)}
.pill{font-size:12px;line-height:1.4;padding:4px 9px;border-radius:20px;background:var(--ws-chip);color:var(--blue);display:inline-flex;align-items:center;gap:5px;overflow-wrap:anywhere}
.pill.active{background:var(--ws-good-bg);color:var(--ws-good)}
.pill.pending{background:var(--ws-warn-bg);color:var(--amber)}
.pill.superseded,.pill.expired{color:var(--muted)}
.pill.deleted{background:var(--ws-bad-bg);color:var(--red)}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin:0 0 18px;
  border:1px solid var(--line);border-radius:13px;background:var(--panel)}
.stat{min-width:0;display:grid;gap:3px;align-content:center;text-align:left;padding:15px 20px;
  position:relative;border:0;border-radius:12px;background:transparent}
.stat+.stat::before{position:absolute;left:0;top:18%;bottom:18%;border-left:1px solid var(--line);content:''}
button.stat:hover{background:var(--ws-nav-current)}
.stat-label,.stat-caption{font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.stat-label{font-weight:550}
button.stat .stat-label::after{content:' ›';font-size:15px;line-height:12px;color:var(--mint)}
.stat-number{font-size:23px;line-height:1.25;letter-spacing:-.5px;font-weight:650;font-variant-numeric:tabular-nums}
#stat-pending{color:var(--mint)}
.meter{height:3px;background:var(--ws-track);border-radius:5px;margin-top:4px;overflow:hidden}
.meter-fill{height:100%;background:var(--mint);width:0}
.workspace{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(340px,1fr);gap:18px;align-items:start}
.view{display:grid;gap:16px;min-width:0;grid-template-columns:minmax(0,1fr)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;overflow:hidden;min-width:0}
.panel-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;padding:17px 20px;border-bottom:1px solid var(--line)}
.panel-head h2{font-size:17px;line-height:1.35;margin:0}
.panel-head p{font-size:13px;color:var(--muted);margin:4px 0 0}
.panel-head p:empty{display:none}
.panel-head>button{font-size:13px;padding:7px 11px}
.panel-body{padding:18px 20px}
.searchbar{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-items:center;gap:8px;
  margin:0 0 16px;padding:6px 7px 6px 12px;border:1px solid var(--ws-line-strong);border-radius:12px;background:var(--panel)}
.searchbar:focus-within{border-color:var(--mint)}
.searchbox{display:flex;align-items:center;gap:4px;color:var(--muted);min-width:0}
.searchbox input{min-width:0;background:transparent;border:0;font-size:15px;padding:8px}
.searchbox input:focus-visible{outline-offset:0;outline-width:2px}
.searchbar button{font-size:14px;padding:8px 16px}
.searchbar .options-toggle{background:transparent;border:0;color:var(--muted);font-size:13px;padding:8px}
.searchbar .options-toggle[aria-expanded=true],.options-toggle:hover{color:var(--mint);background:var(--ws-nav-current)}
.search-options{grid-column:1/-1;display:flex;align-items:end;flex-wrap:wrap;gap:10px 16px;border-top:1px solid var(--line);padding:12px 4px 7px}
.search-options .field{flex:1 1 180px}
.search-options select{font-size:14px;padding:8px 10px;max-width:100%}
.searchbar .search-options .jev-choice{flex:1 1 220px;min-height:39px;margin-bottom:0;font-size:13px}
.search-results .panel-head>div{min-width:0;overflow-wrap:anywhere}
.search-tools{display:flex;flex-wrap:wrap;align-items:start;gap:6px 18px;border-bottom:1px solid var(--line);margin-bottom:2px;padding:0 0 12px}
.search-tools>details{font-size:13px;min-width:0;max-width:100%;overflow-wrap:anywhere}
.search-tools>details[open]{width:100%}
.search-tools .recall-review:not([open]){margin:0;padding:0;border:none;container-type:normal;background:none}
.search-tools>details>summary,.tag-filter>summary{cursor:pointer;color:var(--mint);font-weight:600;font-size:13px}
.search-tools>details>summary{padding:5px 0}
.search-tools .card-top{font-size:13px;line-height:1.4;padding:10px;background:var(--ws-surface-2);border-radius:8px}
.context-choices{display:grid;gap:6px;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));margin:10px 0}
.context-choices label{cursor:pointer}
#recall-selection button{margin:0 8px 6px 0}
.filters{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.filters button{font-size:13px;padding:6px 11px;border-radius:8px;background:transparent}
.filters button.active{background:var(--ws-nav-current);border-color:var(--mint);color:var(--mint);font-weight:600}
.tag-filter{margin:8px 0 12px;overflow-wrap:anywhere}
.tag-filter .filters{display:grid;grid-template-columns:minmax(120px,1fr) auto auto;align-items:end;margin:6px 0;font-size:13px}
.tag-filter .filters button{padding:10px}
.tag-filter .filters select{width:auto}
.list-info{color:var(--muted);font-size:13px;margin:0 0 8px}
.memory-list{display:grid;grid-template-columns:minmax(0,1fr);gap:0}
.memory-card{display:block;text-align:left;width:100%;background:var(--ws-surface-2);border:1px solid var(--line);border-radius:11px;padding:14px;min-width:0;overflow-wrap:anywhere}
.memory-list .memory-card{padding:15px 6px;border:0;border-radius:0;background:transparent}
.memory-list .memory-card+.memory-card{border-top:1px solid var(--line)}
button.memory-card:hover{background:var(--ws-surface-2)}
button.memory-card:hover h3{color:var(--mint)}
.memory-card .card-top{margin-bottom:4px}
.card-top{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:8px}
.kind{font-size:12px;color:var(--mint);font-weight:600}
.memory-card h3{font-size:16px;font-weight:640;line-height:1.35;margin-bottom:5px;overflow-wrap:anywhere}
.memory-card p{font-size:14px;color:var(--muted);margin:0 0 8px;overflow-wrap:anywhere}
button.memory-card p{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.card-bottom{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 10px;font-size:12px;color:var(--muted)}
.card-bottom .source{color:var(--blue)}
.memory-card .match{display:block;font-size:12px;margin-top:5px;color:var(--mint)}
.tag{font-size:12px;background:var(--ws-chip);color:var(--muted);border-radius:5px;padding:3px 7px;display:inline-block;margin:0 5px 3px 0}
.empty{text-align:center;padding:32px 16px;color:var(--muted);font-size:14px;overflow-wrap:anywhere}
.empty-icon{font-size:24px;color:var(--mint);margin-bottom:8px}
.empty strong{display:block;font-size:16px;color:var(--text);margin-bottom:5px}
.empty button{margin-top:16px;font-size:14px}
.graph-wrap{background:radial-gradient(ellipse at center,var(--ws-surface-2) 0,var(--ws-graph-bg) 72%);position:relative;min-height:350px;overflow:hidden}.graph{display:block;width:100%;height:350px;touch-action:none}.graph-tools{position:absolute;top:12px;right:12px;display:flex;gap:4px;z-index:1}.graph-tools button{font-size:13px;padding:4px 9px;background:var(--ws-surface-2)}.graph-empty{position:absolute;inset:45px 18px;pointer-events:none;display:flex;align-items:center;justify-content:center}.graph-caption{font-size:11px;color:var(--muted);padding:10px 20px 15px}.graph line{stroke:var(--ws-line-strong);stroke-width:1.3}.graph .node{cursor:pointer}.graph .node circle{stroke:var(--ws-surface);stroke-width:6}.graph .node:hover circle,.graph .node:focus circle{stroke:var(--ws-text);stroke-width:3}.graph text{fill:var(--ws-text);font-size:11px;text-anchor:middle;pointer-events:none;paint-order:stroke;stroke:var(--ws-surface);stroke-width:4px;stroke-linejoin:round}.legend{display:flex;gap:13px;flex-wrap:wrap;font-size:10px;color:var(--muted)}.legend span:before{content:'●';margin-right:5px}.legend .fact{color:var(--ws-kind-fact)}.legend .preference{color:var(--ws-kind-preference)}.legend .episode{color:var(--ws-kind-episode)}.legend .procedure{color:var(--ws-kind-procedure)}.wide{grid-column:1/-1}.activity-table{width:100%;border-collapse:collapse;text-align:left;font-size:12px}.activity-table th{font-size:10px;text-transform:uppercase;letter-spacing:.8px;color:var(--muted);font-weight:600}.activity-table td,.activity-table th{padding:12px 15px;border-bottom:1px solid var(--line)}.activity-table tr:last-child td{border-bottom:none}.notice{background:var(--ws-info-bg);border:1px solid var(--ws-info-line);border-radius:10px;padding:12px 16px;font-size:12px;color:var(--ws-text);margin-bottom:20px}.notice.error{background:var(--ws-bad-bg);border-color:var(--ws-bad-line);color:var(--ws-bad)}[hidden]{display:none!important}.footer{font-size:12px;color:var(--muted);margin-top:22px;display:flex;flex-wrap:wrap;gap:8px 20px;justify-content:space-between}.review-info{border-left:3px solid var(--amber);background:var(--ws-warn-bg);padding:13px 16px;font-size:12px;color:var(--ws-text);margin-bottom:16px}.modal{border:1px solid var(--ws-line-strong);color:var(--text);background:var(--ws-surface);border-radius:18px;width:min(650px,calc(100vw - 30px));max-height:90vh;padding:0;box-shadow:var(--ws-shadow)}.modal::backdrop{background:var(--ws-overlay);backdrop-filter:blur(4px)}.modal-header{padding:18px 22px;position:sticky;top:0;z-index:1;background:var(--panel);border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center;gap:20px}.modal-header h2{margin:0;font-size:19px;overflow-wrap:anywhere}.close{border:0;background:transparent;font-size:22px;padding:0 7px;color:var(--muted)}.modal-body{padding:18px 22px;overflow-wrap:anywhere}.modal-actions{position:sticky;bottom:0;background:var(--panel);display:flex;gap:8px;flex-wrap:wrap;padding:14px 0;border-top:1px solid var(--line);margin-top:20px;font-size:14px}.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:15px}.field{display:grid;grid-template-columns:minmax(0,1fr);min-width:0;gap:6px;font-size:13px;color:var(--ws-muted)}.field.full{grid-column:1/-1}.field small{font-size:10px}.form-actions{margin-top:22px;display:flex;gap:8px;justify-content:flex-end}.detail-content{white-space:pre-wrap;line-height:1.75;font-size:14px;margin:18px 0 20px;color:var(--ws-text)}.metadata{display:grid;grid-template-columns:110px minmax(0,1fr);gap:9px;font-size:14px;margin:18px 0}.metadata dt{color:var(--muted)}.metadata dd{margin:0;white-space:pre-wrap}.detail-section{border-top:1px solid var(--line);padding-top:17px;margin-top:19px}.detail-section h3{font-size:12px;text-transform:uppercase;letter-spacing:1px;color:var(--muted)}.timeline{border-left:1px solid var(--ws-line-strong);margin-left:5px;padding-left:18px;display:grid;gap:15px}.timeline-item{position:relative;font-size:12px}.timeline-item:before{content:'';position:absolute;left:-23px;top:6px;width:8px;height:8px;border-radius:50%;background:var(--blue)}.timeline-item small{display:block;font-size:10px;margin-top:3px}.related-button{display:block;width:100%;text-align:left;margin:7px 0;font-size:12px}.action-help{font-size:12px;color:var(--muted);margin-bottom:17px}.inline-error{color:var(--red);font-size:12px;margin:12px 0}.pending-count{margin-left:auto;background:var(--ws-warn-bg);color:var(--amber);border-radius:6px;padding:1px 6px;font-size:12px;font-weight:650}.view:focus{outline:none}
.jev-choice{display:flex;align-items:center;gap:8px;flex:1 0 100%;font-size:12px;color:var(--muted);cursor:pointer}.searchbar .jev-choice input{width:auto;min-width:0;flex:0 0 auto;margin:0;accent-color:var(--mint)}.map-link{color:var(--blue);align-self:center}.evidence-preview{white-space:pre-wrap;max-height:260px;overflow:auto}

.notice{margin:0 0 12px;font-size:13px}
.source-check{margin:14px 0;padding:12px 14px;border-radius:10px;background:var(--ws-surface-2);display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.source-check .pill{font-size:13px;display:block;flex:1 1 215px;border-radius:7px;margin:0;padding:0;color:var(--text);background:none}
.source-check button{font-size:13px;background:var(--panel)}
.source-check h3{width:100%;margin:0;font-size:14px}
.timeline small,.field small{font-size:12px}
.modal input,.modal select,.modal textarea{font-size:14px}
.modal .evidence-preview{font-size:13px;padding:14px;background:var(--ws-surface-2);border-radius:10px}
.modal .detail-section summary,summary{cursor:pointer}
.modal .detail-section h3{font-size:14px;text-transform:none;letter-spacing:0;color:var(--text);margin-bottom:8px}
.modal-actions .danger{margin-left:auto}
#feedback-form .close{font-size:14px}
#feedback .close{font-size:14px}
#feedback-form summary{padding:7px 0}
#task-recall-review{margin:14px 20px 0}
.task-use{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}
.task-use article{background:var(--panel);padding:14px 16px}
.task-use .card-bottom{align-items:center;font-size:13px}
.task-use .card-bottom button{font-size:13px;padding:7px 10px}
.task-use .coverage{margin:0}
.task-use summary{font-size:13px;margin-bottom:4px}
.task-use .coverage p{font-size:13px}
.task-use .card-top,.memory-list .card-top{flex-wrap:wrap}
.task-use .card-top>.kind{overflow-wrap:anywhere}
.memory-list .card-top small{font-size:12px}
.searchbar input::placeholder{opacity:1;color:var(--muted)}
[data-view] .pending-count{flex:none;font-variant-numeric:tabular-nums}
@media(max-width:380px){.nav button{gap:2px}.nav .pending-count{padding:0 4px}}
@media(max-width:355px){.top-actions button{font-size:12px}.searchbar:has(.search-options:not([hidden])) .searchbox{grid-column:1/-1}}

.task-use details>summary,.activity-table summary{color:var(--mint);font-weight:600}
.task-use details{margin:8px 0}
.task-use .recall-review{margin-top:0}
.activity-table{font-size:13px;table-layout:fixed}
.activity-table th{font-size:12px;text-transform:none;letter-spacing:0}
.activity-table th:nth-child(2){width:38%}
.activity-table td{vertical-align:top;overflow-wrap:anywhere}
.activity-table .related-button,.task-use .related-button{font-size:13px;overflow-wrap:anywhere}
.action-help{font-size:14px;line-height:1.45}
@media(min-width:1450px){.graph,.graph-wrap{min-height:405px}.graph{height:405px}}
@media(max-width:1130px){
  .workspace{grid-template-columns:minmax(0,1fr)}
  .stat{padding:12px 14px}
  .graph,.graph-wrap{min-height:340px}
}
@media(max-width:960px){
  .app{display:block}
  .sidebar{position:static;display:grid;grid-template-columns:1fr minmax(210px,auto);height:auto;overflow:visible;
    padding:12px 20px;gap:10px 20px;border:0;border-bottom:1px solid var(--line)}
  .brand{font-size:16px}
  .brand small{display:none}
  .logo{width:30px;height:30px}
  .brand svg{width:20px;height:20px}
  .project-block{display:flex;align-items:center;gap:8px}
  .project-block label{margin:0}
  .nav{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:3px}
  .nav button{flex:1 1 auto;gap:4px;justify-content:center;white-space:nowrap;font-size:13px;padding:6px}
  .nav-symbol,.nav-long{display:none}
  .nav-short{display:inline}
  .pending-count{margin-left:0;font-size:11px}
  .main{padding:14px 20px}
}
@media(max-width:720px){
  .sidebar{grid-template-columns:auto minmax(0,1fr);padding:10px 14px;gap:8px 14px}
  .nav{display:grid;grid-template-columns:repeat(12,minmax(0,1fr))}
  .nav button{grid-column:span 3;font-size:13px;padding:6px 1px}
  .nav button[data-view=graph]{grid-column:span 2}
  .nav button:nth-child(n+4){grid-column:span 4}
  .main{padding:10px 14px 22px}
  .topbar{margin:15px 0 12px;gap:9px;flex-wrap:wrap}
  .topbar h1{font-size:23px;margin:0}
  .topbar .top-actions button{padding:8px 11px;font-size:13px}
  .heading p{display:none}
  .searchbar{gap:4px;padding:4px 4px 4px 7px;margin-bottom:12px}
  .searchbar button{font-size:13px;padding:9px 11px}
  .searchbar input{font-size:14px;padding:7px 4px}
  .searchbox svg{display:none}
  .search-options{gap:8px;padding:10px 3px 0}
  .searchbar .options-toggle{font-size:12px;padding:8px 5px}
  .stats{grid-template-columns:repeat(2,minmax(0,1fr));margin-bottom:12px}
  .stat-number{font-size:21px}
  .stat-caption,.meter{display:none}
  .stats .secondary-stat{display:none}
  .panel-head,.panel-body{padding:14px}
  .panel-head h2{font-size:16px}
  .panel-head p{font-size:13px}
  .panel-head>button{padding:7px 10px}
  .legend{gap:8px}
  .graph,.graph-wrap{min-height:300px}.graph{height:300px}
  .footer{gap:6px;margin-top:16px}
  .activity-table,.activity-table tbody{display:block}
  .activity-table thead{position:absolute;clip-path:inset(100%);height:1px;width:1px;overflow:hidden}
  .activity-table tr{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:6px;
    padding:12px 16px;border-bottom:1px solid var(--line)}
  .activity-table td{display:block;border:0;padding:0}
  .activity-table td:nth-child(1),.activity-table td:nth-child(2){grid-column:1/-1}
  .activity-table td:nth-child(3),.activity-table td:nth-child(4){color:var(--muted)}
  .activity-table td:nth-child(4){text-align:right}
  .form-grid{grid-template-columns:minmax(0,1fr)}
  .field.full{grid-column:auto}
  .modal-body,.modal-header{padding:16px}
  .modal-actions{font-size:13px}
  .modal-actions .danger{margin-left:0}
  .metadata{grid-template-columns:85px minmax(0,1fr);font-size:13px}
  .tag-filter .filters{grid-template-columns:minmax(0,1fr) auto}
  .tag-filter label{grid-column:1/-1}
  .tag-filter .filters select{width:100%}
  .memory-list .memory-card{padding:13px 2px}
  .memory-card h3{font-size:15px}
  .search-tools{gap:4px 14px}
}
@media(max-width:380px){
  button.stat .stat-label::after{content:none}
  .nav button{font-size:12px}
  .topbar h1{font-size:21px}
  .project-block label{display:none}
  .searchbar button{padding:8px}
}
@media(prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
__WORKSPACE_NAV_STYLE__.stats[hidden]{display:none}</style></head><body>
<div class="app">
<aside class="sidebar">
  <div class="brand"><span class="logo" aria-hidden="true"><svg viewBox="0 0 24 24">
    <circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/><circle cx="12" cy="18" r="3"/>
    <path d="M9 6h6M7.5 9l3.2 6.2M16.5 9l-3.2 6.2"/></svg></span>
    <span>Brain<small>Memory workspace</small></span>
  </div>
  <div class="project-block"><label for="project">Project</label><select id="project" aria-label="Current project"><option value="general">General</option></select></div>
  <nav class="nav" aria-label="Memory navigation">
    <button data-view="overview" aria-current="page" aria-label="Overview">
      <svg class="nav-symbol" aria-hidden="true" viewBox="0 0 24 24"><path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"/></svg>
      Overview</button>
    <button data-view="library" aria-label="Memory library">
      <svg class="nav-symbol" aria-hidden="true" viewBox="0 0 24 24"><path d="M4 4v16M8 4v16M12 4v16M16 5l4 15"/></svg>
      <span class="nav-long">Memory library</span><span class="nav-short">Library</span></button>
    <button data-view="graph" aria-label="Relationships">
      <svg class="nav-symbol" aria-hidden="true" viewBox="0 0 24 24"><circle cx="6" cy="12" r="3"/><circle cx="18" cy="5" r="3"/><circle cx="18" cy="19" r="3"/><path d="M9 10.5l6-4M9 13.5l6 4"/></svg>
      <span class="nav-long">Relationships</span><span class="nav-short">Map</span></button>
    <button data-view="review" aria-label="Review queue">
      <svg class="nav-symbol" aria-hidden="true" viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="17" rx="3"/><path d="M9 3h6v3H9zM8 13l3 3 5-6"/></svg>
      <span class="nav-long">Review queue</span><span class="nav-short">Review</span><span id="nav-pending" class="pending-count" hidden></span></button>
    <button data-view="inbox" aria-label="Session inbox">
      <svg class="nav-symbol" aria-hidden="true" viewBox="0 0 24 24"><path d="M6 5h12l3 9v5H3v-5L6 5zM3 14h5l2 3h4l2-3h5"/></svg>
      <span class="nav-long">Session inbox</span><span class="nav-short">Inbox</span><span id="nav-inbox" class="pending-count" hidden></span></button>
    <button data-view="curator" aria-label="Curator health">
      <svg class="nav-symbol" aria-hidden="true" viewBox="0 0 24 24"><path d="M2 12h5l3-8 4 16 3-8h5"/></svg>
      <span class="nav-long">Curator health</span><span class="nav-short">Health</span></button>
    <button data-view="activity" aria-label="Recall activity">
      <svg class="nav-symbol" aria-hidden="true" viewBox="0 0 24 24"><path d="M3 4v6h6M3 10a9 9 0 1 1 1 7M12 7v5l4 2"/></svg>
      <span class="nav-long">Recall activity</span><span class="nav-short">Activity</span></button>
  </nav>
</aside>
<main class="main">__WORKSPACE_NAV__
<div class="topbar heading">
  <div><h1 id="page-title">Project memory</h1><p id="page-description">Search reviewed memories or check what needs your attention.</p></div>
  <div class="top-actions">
    <button id="refresh" title="Apply pending updates or retry a failed refresh" hidden>Refresh</button>
    <button id="add" class="primary" aria-label="Add memory">+ Add memory</button>
  </div>
</div>
<div id="notice" class="notice" role="status" aria-live="polite" hidden></div>
<div id="project-search"></div>
<section class="stats" aria-label="Memory statistics">
  <button class="stat" id="jump-library"><span class="stat-label">Reviewed memories</span><span class="stat-number" id="stat-active">—</span><span class="stat-caption">Open library</span></button>
  <button class="stat" id="jump-review"><span class="stat-label">Awaiting review</span><span class="stat-number" id="stat-pending">—</span><span class="stat-caption">Open review queue</span></button>
  <button class="stat secondary-stat" id="jump-activity"><span class="stat-label">Latest lookup</span><span class="stat-number" id="stat-speed">—</span><span class="stat-caption" id="stat-speed-caption">No searches yet</span></button>
  <div class="stat secondary-stat"><div class="stat-label">Storage · all projects</div><div class="stat-number" id="stat-storage">—</div><div class="stat-caption" id="stat-storage-caption">Checking limit</div><div class="meter"><div class="meter-fill" id="storage-fill"></div></div></div>
</section>
<section id="view" class="view" tabindex="-1"></section>
<footer class="footer"><p id="memory-connection" role="status">Connecting to memory…</p><span id="footer-storage">Checking application storage…</span></footer>
</main></div>
<dialog id="detail" class="modal" aria-labelledby="detail-title"><div class="modal-header"><h2 id="detail-title">Memory</h2><button class="close" data-close="detail" aria-label="Close memory details">×</button></div><div id="detail-body" class="modal-body"></div></dialog>
<dialog id="editor" class="modal" aria-labelledby="editor-title"><div class="modal-header"><h2 id="editor-title">Add a memory</h2><button class="close" data-close="editor" aria-label="Close memory form">×</button></div><form id="memory-form" class="modal-body"><p class="action-help">Save a concise proposal. It becomes available to every lead orchestrator after an explicit review.</p><div class="form-grid"><label class="field">Project<input id="new-project" required maxlength="100" autocomplete="off"></label><label class="field">Memory type<select id="new-kind"><option value="fact">Fact</option><option value="preference">Preference</option><option value="episode">Problem &amp; solution</option><option value="procedure">Procedure</option></select></label><label class="field full">Title<input id="new-title" required maxlength="160" placeholder="A useful, specific heading"></label><label class="field full">What should be remembered?<textarea id="new-content" required maxlength="3000" placeholder="Keep the lasting insight, including any conditions that matter."></textarea></label><div id="episode-fields" class="field full" hidden><label class="field">Problem<input id="episode-problem" maxlength="1000"></label><label class="field">Action<input id="episode-action" maxlength="1000"></label><label class="field">Outcome<input id="episode-outcome" maxlength="1000"></label></div><label class="field">Source type<select id="new-source-type"><option value="user">User source note</option><option value="task">Finalized task evidence</option></select></label><div id="task-source-fields" class="field full" hidden><label>Finalized task<select id="new-task"></select></label><button id="load-source-tasks" type="button">Reload tasks</button><p id="task-source-status" class="muted"></p></div><label class="field full">Evidence or source note<textarea id="new-source" required maxlength="1000" placeholder="Where did this knowledge come from? What supports it?"></textarea><small>User notes support manual proposals. Task evidence is rechecked before approval.</small></label><label class="field">Tags<input id="new-tags" maxlength="500" placeholder="Optional, separated by commas"></label><label class="field">Importance<select id="new-importance"><option value="0.5">Normal</option><option value="0.9">High · recurring or critical</option><option value="0.2">Low · occasional detail</option></select></label></div><div id="editor-error" class="inline-error" role="alert" hidden></div><div class="form-actions"><button type="button" data-close="editor">Cancel</button><button class="primary" type="submit">Save for review</button></div></form></dialog>
<dialog id="action" class="modal" aria-labelledby="action-title"><div class="modal-header"><h2 id="action-title">Update memory</h2><button class="close" data-close="action" aria-label="Close action">×</button></div><form id="action-form" class="modal-body"><div id="action-fields"></div><div id="action-error" class="inline-error" role="alert" hidden></div><div class="form-actions"><button type="button" data-close="action">Cancel</button><button id="action-submit" class="primary" type="submit">Save</button></div></form></dialog>
<dialog id="feedback" class="modal" aria-labelledby="feedback-title"><div class="modal-header"><h2 id="feedback-title">Review memory usefulness</h2><button class="close" data-close="feedback" aria-label="Close usefulness review">Close</button></div><form id="feedback-form" class="modal-body"><p class="action-help">Compare the supplied memories with the accepted answer. This records your judgment, not a measured causal effect.</p><p id="feedback-task"></p><details open><summary>Saved memory context</summary><pre id="feedback-context" class="evidence-preview"></pre></details><details><summary>Accepted answer</summary><pre id="feedback-answer" class="evidence-preview"></pre></details><p id="feedback-limits" class="muted"></p><div class="form-grid"><label class="field">Rating<select id="feedback-rating"><option value="helped">Helped</option><option value="neutral">Neutral</option><option value="harmful">Harmful</option></select></label><label class="field">Reviewer<input id="feedback-reviewer" required maxlength="100"></label><label class="field full">Evidence<textarea id="feedback-note" required minlength="20" maxlength="1000" placeholder="What in the answer shows that memory helped, was irrelevant, or caused a problem?"></textarea></label></div><p id="feedback-error" class="inline-error" role="alert"></p><div class="form-actions"><button type="button" data-close="feedback">Cancel</button><button type="submit" class="primary">Save review</button></div></form></dialog>
<script nonce="__NONCE__">
'use strict';
const $ = id => document.getElementById(id);
__RETRIEVAL_SCRIPT__
__PERFORMANCE_SCRIPT__
__GRAPH_SCRIPT__
__GRAPH_PANEL_SCRIPT__
__FEATURE_SCRIPT__
__USEFULNESS_UI_SCRIPT__
__INBOX_UI_SCRIPT__
const token = document.querySelector('meta[name="brain-token"]').content;
const state = {view:'overview',project:'general',projectInitialized:false,status:null,snapshot:{memories:[],relations:[],traces:[]},filter:'active',searchResults:null,reviewMemories:null,query:'',retrievalStrategy:'auto',jevRanking:false,detail:null,action:null,sequence:0,cursor:0,pending:0,recallRevision:null,usage:null,usageRevision:null,connectionError:false,run:new URLSearchParams(location.hash.slice(1)).get('run')||'',polling:false,inbox:null,inboxScope:'all',inboxDetail:null,inboxScanning:false,curator:null,curatorBusy:false};
const kinds = {fact:'Fact',preference:'Preference',episode:'Problem & solution',procedure:'Procedure'};
const colors = {fact:'var(--ws-kind-fact)',preference:'var(--ws-kind-preference)',episode:'var(--ws-kind-episode)',procedure:'var(--ws-kind-procedure)'};
const titles = {
  overview:['Project memory','Search reviewed memories or check what needs your attention.'],
  library:['Memory library','Search all reviewed memories or filter recent entries below.'],
  graph:['Relationships','Explore connections between memories and review potential links.'],
  review:['Review queue','Check each proposal and its source before making it available for recall.'],
  inbox:['Session inbox','Review summaries from finished Claude Code and Codex sessions.'],
  curator:['Curator health','Find possible conflicts, duplicates and outdated guidance.'],
  activity:['Recall activity','See what searches returned and what workers received.']
};
function el(tag,cls,text){const node=document.createElement(tag);if(cls)node.className=cls;if(text!==undefined)node.textContent=String(text);return node;}
function button(text,fn,cls){const node=el('button',cls,text);node.type='button';node.addEventListener('click',fn);return node;}
function date(value){if(!value)return 'Not recorded';const d=new Date(value);return Number.isNaN(d.valueOf())?String(value):d.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'});}
function bytes(value){if(value==null||!Number.isFinite(Number(value)))return '—';const n=Number(value);if(n>=1073741824)return (n/1073741824).toFixed(2)+' GiB';if(n>=1048576)return (n/1048576).toFixed(1)+' MiB';if(n>=1024)return (n/1024).toFixed(0)+' KiB';return n+' B';}
function notice(message,error=false){if(state.maintenanceWarning)message=(message?message+' ':'')+state.maintenanceWarning;$('notice').textContent=message;$('notice').classList.toggle('error',error);$('notice').hidden=!message;}
const SEARCH_TIMEOUT_MS=70000;
async function api(path,body,waitMs=15000){const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),waitMs);const options={headers:{'X-Brain-Token':token},cache:'no-store',credentials:'same-origin',signal:controller.signal};if(body!==undefined){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(body);}try{let response;try{response=await fetch(path,options);}catch(e){throw new Error(e.name==='AbortError'?(path==='/api/search'?'Search took longer than '+Math.round(waitMs/1000)+' seconds, so the page stopped waiting. Jev ranking may still finish on the server and count toward usage. Wait a minute before searching again.':'The memory service took too long. It will retry.'):'The dashboard is disconnected. Reopen it from the Orchestrator shortcut.');}let result;try{result=await response.json();}catch(e){throw new Error(response.status===503?'The dashboard is busy. Wait a moment and retry.':'The dashboard returned an unreadable response. Refresh or reopen it.');}if(result?.write_status?.cleanup_pending)state.maintenanceWarning='Saved, but storage reservation cleanup needs inspection.';if(!response.ok)throw new Error(result.error||'The request could not be completed.');return result;}finally{clearTimeout(timeout);}}
function projectQuery(){return '?project_id='+encodeURIComponent(state.project);}
function renderRefreshButton(){const n=state.pending;$('refresh').hidden=!n&&!state.connectionError;$('refresh').textContent=n?'Apply pending updates':'Retry now';$('refresh').title=n?'Changes are waiting while you read or edit. Apply them when ready.':'Retry the interrupted connection';}
function renderCrumbs(){
  const scope=new URLSearchParams(location.hash.slice(1));
  if(state.projectInitialized)scope.set('project',state.project);
  if(state.run)scope.set('run',state.run);else scope.delete('run');
  const hash=scope.size?'#'+scope:'', query=scope.size?'?'+scope:'';
  $('crumb-jev').href='/jev'+hash;$('crumb-skills').href='/skills'+hash;
  for(const page of ['usage','tasks','contributions'])$('crumb-'+page).href='/'+page+query;
  $('crumb-viewer').href='/'+query;$('crumb-experiments').href='/experiments';$('crumb-lead').href='/'+query+'#lead';
}
function safeToApply(){const selection=window.getSelection();return !$('detail').open&&!$('editor').open&&!$('action').open&&!$('feedback').open&&!state.searchResults&&state.view!=='graph'&&!document.querySelector('#view details[open]')&&!document.querySelector('.searchbar[aria-busy=true]')&&!document.activeElement?.matches('input,textarea')&&(!selection||selection.isCollapsed);}
function saveScope(){const hash=new URLSearchParams({project:state.project});if(state.run)hash.set('run',state.run);history.replaceState(null,'','#'+hash);}
function connection(message){
  state.connectionError=Boolean(message);renderRefreshButton();
  $('memory-connection').classList.toggle('offline',Boolean(message));
  $('memory-connection').textContent=message||(document.hidden?'Updates paused while hidden':'Connected · checks every 10 seconds');
}
async function poll(){if(document.hidden||$('refresh').disabled||state.polling)return;state.polling=true;const project=state.project,cursor=state.cursor,recallRevision=state.recallRevision,usageRevision=state.usageRevision,retrying=state.connectionError;try{const [feed,usage]=await Promise.all([api('/api/changes'+projectQuery()+'&after='+cursor),api('/api/usage'+projectQuery())]);if(project!==state.project||cursor!==state.cursor||document.hidden)return;connection();let pending=(feed.changes||[]).length;if(retrying||usage.revision!==usageRevision||feed.resync_required||(typeof feed.recall_revision==='string'&&feed.recall_revision!==recallRevision))pending=Math.max(pending,1);if(pending<=0)return;if(safeToApply()){if(await refresh(true,true))notice('Applied changes made elsewhere.');}else{state.pending=pending;renderRefreshButton();}}catch(e){connection('Updates interrupted · '+e.message);}finally{state.polling=false;}}
async function refresh(silent=false,automatic=false){const seq=++state.sequence;$('refresh').disabled=true;try{const status=await api('/api/status');if(seq!==state.sequence)return false;state.status=status;if(!state.projectInitialized){const wanted=new URLSearchParams(location.hash.slice(1)).get('project');state.project=typeof wanted==='string'&&wanted.trim()&&wanted.length<=160?wanted.trim():(status.projects||[]).includes('agent-orchestrator')?'agent-orchestrator':((status.projects||[])[0]||'general');state.projectInitialized=true;saveScope();}const projects=[...new Set([...(status.projects||[]),state.project])].sort();$('project').replaceChildren(...projects.map(name=>{const option=el('option','',name);option.value=name;return option;}));$('project').value=state.project;renderCrumbs();
// Capture the change head BEFORE the snapshot: a concurrent write then remains
// visible to the next poll instead of being skipped by a newer cursor.
const feed=await api('/api/changes'+projectQuery()+'&after='+state.cursor);if(seq!==state.sequence)return false;const [snapshot,pending,usage]=await Promise.all([api('/api/snapshot'+projectQuery()),api('/api/memories'+projectQuery()+'&status=pending'),api('/api/usage'+projectQuery())]);if(seq!==state.sequence)return false;if(automatic&&(document.hidden||!safeToApply())){state.pending=Math.max(1,(feed.changes||[]).length);renderRefreshButton();return false;}graphCache=null;state.snapshot={memories:[],relations:[],traces:[],...snapshot};state.searchResults=null;state.reviewMemories=pending;state.usage=usage;state.usageRevision=usage.revision;state.cursor=Number(feed.head)||0;state.recallRevision=feed.recall_revision??null;state.pending=0;render();connection();if(!silent)notice('');return true;}catch(e){notice(e.message,true);connection('Updates interrupted · '+e.message);return false;}finally{if(seq===state.sequence)$('refresh').disabled=false;}}
function lookupTime(value){return typeof value==='number'&&Number.isFinite(value)&&value>=0?value.toFixed(1)+' ms':'Not recorded';}
function memories(){return state.snapshot.memories||[];}
function renderNavCount(badge,total){
  badge.hidden=!total;
  if(total==null){badge.title='';badge.parentElement.removeAttribute('aria-description');return;}
  badge.textContent=total>99?'99+':String(total);
  badge.title=total+' awaiting review';
  badge.parentElement.setAttribute('aria-description',badge.title);
}
function renderStats(){
  const status=state.snapshot.status||state.status||{},storage=status.storage||{};
  const counts=status.project_counts?.[state.project];
  const active=counts?.active??memories().filter(m=>m.status==='active').length;
  const pending=counts?.pending??memories().filter(m=>m.status==='pending').length;
  $('stat-active').textContent=active;
  $('stat-pending').textContent=pending;
  renderNavCount($('nav-pending'),pending);
  $('stat-storage').textContent=bytes(storage.brain_bytes);
  $('stat-storage-caption').textContent=storage.brain_limit_bytes?'of '+bytes(storage.brain_limit_bytes)+' memory limit':'Limit unavailable';
  $('storage-fill').style.width=storage.brain_limit_bytes?Math.min(100,100*(Number(storage.brain_bytes)||0)/storage.brain_limit_bytes)+'%':'0%';
  const latest=[...(state.snapshot.traces||[])].sort((a,b)=>String(b.created_at).localeCompare(String(a.created_at)))[0];
  const hits=latest?.memory_ids?.length;
  const results=hits==null?'':hits+(hits===1?' result · ':' results · ');
  $('stat-speed').textContent=latest?lookupTime(latest.elapsed_ms):'—';
  $('stat-speed-caption').textContent=latest?results+date(latest.created_at):'No searches yet in this project';
  $('footer-storage').textContent='Memory '+bytes(storage.brain_bytes)+' / '+bytes(storage.brain_limit_bytes)+' · App data '+bytes(storage.total_bytes)+' / '+bytes(storage.total_limit_bytes)+' · '+(storage.status||'Checking');
  if(['blocked','full','over_limit'].includes(storage.status))notice('Storage has reached its limit. New writes may pause until eligible data is removed.',true);
}
function setView(view){
  state.view=view;state.searchResults=null;state.query='';state.jevRanking=false;
  notice('');render();window.scrollTo(0,0);$('view').focus({preventScroll:true});
}
function render(){
  disposeGraphView();renderStats();renderRefreshButton();renderCrumbs();
  const searching=Boolean(state.searchResults);
  document.querySelector('.stats').hidden=state.view!=='overview'||searching;
  document.querySelectorAll('[data-view]').forEach(node=>{
    if(node.dataset.view===state.view)node.setAttribute('aria-current','page');
    else node.removeAttribute('aria-current');
  });
  $('page-title').textContent=titles[state.view][0];
  $('page-description').textContent=titles[state.view][1];
  $('project-search').replaceChildren();
  const target=$('view');target.replaceChildren();
  if(state.view==='overview'||state.view==='library'){
    $('project-search').append(searchForm());
    if(searching){target.append(searchPanel());return;}
    if(state.view==='library'){target.append(libraryPanel(false));return;}
    const layout=el('div','workspace');
    layout.append(libraryPanel(true),graphPanel());
    target.append(layout);
    if(state.snapshot.traces?.length)target.append(activityPanel());
    if(state.usage?.tasks?.length)target.append(workerUsePanel());
  }else if(state.view==='graph')target.append(graphPanel());
  else if(state.view==='review')target.append(reviewPanel());
  else if(state.view==='inbox')target.append(inboxPanel());
  else if(state.view==='curator')target.append(curatorPanel());
  else target.append(workerUsePanel(),activityPanel());
}
function panel(title,description){const node=el('section','panel');const header=el('div','panel-head');const group=el('div');group.append(el('h2','',title),el('p','',description));header.append(group);node.append(header);return {node,header};}
function empty(title,description,icon='◇'){const box=el('div','empty');box.append(el('div','empty-icon',icon),el('strong','',title),el('div','',description));return box;}
function recallReason(memory){const reason=String(memory.reason||'');const match=reason.match(/^Related by (\w+) to ([a-f0-9]+); hop (\d+)/);if(match){const source=memories().find(m=>m.id===match[2]);return source?'Connected to '+source.title+'.':'Found through an approved memory connection.';}return reason.startsWith('Keyword or alias')?'Matches your search wording or a saved alias.':reason;}
function memoryCard(memory){
  const card=button('',()=>showDetail(memory.id),'memory-card');
  const top=el('div','card-top'),bottom=el('div','card-bottom');
  top.append(el('span','kind',kinds[memory.kind]||memory.kind));
  const scheduled=memory.status==='active'&&memory.validity_state==='scheduled';
  if(memory.status!=='active'||scheduled)
    top.append(el('span','pill '+memory.status,scheduled?'Scheduled':memory.status==='pending'?'Needs review':memory.status));
  else top.append(el('small','',date(memory.created_at)));
  const origin=memory.source?.type==='memory_reference'?'Linked from '+memory.source.project_id:
    memory.source?.type==='task'?'Task evidence':'User source';
  bottom.append(el('span','source',origin),el('span','',memory.reviewer?'Reviewed by '+memory.reviewer:date(memory.created_at)));
  card.append(top,el('h3','',memory.title||'Untitled memory'),
    el('p','',memory.content||'The content of this memory is no longer retained.'),bottom);
  if(memory.reason)card.append(el('small','match',recallReason(memory)));
  return card;
}
function searchForm(){
  const search=el('form','searchbar'),box=el('div','searchbox'),input=el('input');
  search.setAttribute('role','search');
  input.type='search';input.maxLength=500;input.required=true;input.placeholder='Search memories';
  input.setAttribute('aria-label','Search project memories');input.value=state.query;
  input.addEventListener('input',()=>{state.query=input.value;});
  box.append(input);
  const submit=el('button','primary','Search');submit.type='submit';
  const options=el('div','search-options');options.id='search-options';options.hidden=true;
  const toggle=button('Options',()=>{options.hidden=!options.hidden;updateToggle();},'options-toggle');
  toggle.setAttribute('aria-controls',options.id);toggle.setAttribute('aria-label','Search options');
  function updateToggle(){
    toggle.setAttribute('aria-expanded',String(!options.hidden));
    toggle.textContent=(state.jevRanking?'Jev · billed':'Options')+(options.hidden?' ▾':' ▴');
    toggle.title=state.jevRanking?'Paid Jev ranking enabled. Open options to turn it off.':'Retrieval method, depth and optional Jev ranking';
  }
  function choice(name,key,values){
    const label=el('label','field',name),select=el('select');select.setAttribute('aria-label',name);
    for(const [value,title] of values){const option=el('option','',title);option.value=value;select.append(option);}
    select.value=state[key]||values[0][0];
    select.addEventListener('change',()=>{state[key]=select.value;});
    label.append(select);options.append(label);return select;
  }
  const mode=choice('Retrieval method','retrievalStrategy',[['auto','Automatic'],['keyword','Keywords only'],
    ['graph','Keywords + relationships'],['semantic','Semantic fallback']]);
  const depth=choice('Recall depth','recallDepth',[['balanced','Balanced · up to 12'],['compact','Compact · up to 6'],['deep','Deep · up to 24']]);
  const jevLabel=el('label','jev-choice'),jevInput=el('input');jevInput.type='checkbox';
  jevInput.checked=Boolean(state.jevRanking);
  jevInput.addEventListener('change',()=>{state.jevRanking=jevInput.checked;updateToggle();});
  jevLabel.append(jevInput,document.createTextNode('Use Jev ranking (OpenRouter, billed)'));
  options.append(jevLabel);updateToggle();search.append(box,toggle,submit,options);
  search.addEventListener('submit',async event=>{
    event.preventDefault();
    if(!input.value.trim()||submit.disabled)return;
    const query=input.value.trim(),project=state.project;
    const current=()=>search.isConnected&&project===state.project;
    for(const control of [submit,input,mode,depth,jevInput])control.disabled=true;
    submit.textContent='Searching…';search.setAttribute('aria-busy','true');
    try{
      const found=await api('/api/search',{query,project_id:project,strategy:mode.value,depth:depth.value,jev:jevInput.checked},SEARCH_TIMEOUT_MS);
      if(!current())return;
      state.query=query;state.searchResults=found;
      if(found.trace_id){
        state.snapshot.traces.unshift({id:found.trace_id,created_at:new Date().toISOString(),elapsed_ms:found.lookup_ms??null,
          memory_ids:found.results.map(m=>m.id),retrieval:found.retrieval});
        state.snapshot.traces=state.snapshot.traces.slice(0,30);
      }
      notice('');render();$('view').focus({preventScroll:true});
    }catch(error){if(current())notice(error.message,true);}
    finally{
      for(const control of [submit,input,mode,depth,jevInput])control.disabled=false;
      submit.textContent='Search';search.removeAttribute('aria-busy');
    }
  });
  return search;
}
function searchPanel(){
  const found=state.searchResults,rows=found.results||[];
  const title=rows.length+' result'+(rows.length===1?'':'s')+' for “'+found.query+'”';
  const result=panel(title,'Search completed in '+lookupTime(found.elapsed_ms));
  result.node.classList.add('search-results');
  result.header.querySelector('h2').setAttribute('role','status');
  result.header.append(button('Clear search',()=>{
    state.searchResults=null;state.query='';state.jevRanking=false;notice('');render();
    document.querySelector('.searchbox input')?.focus();
  }));
  const body=el('div','panel-body'),tools=el('div','search-tools');
  if(found.recall_incomplete)body.append(el('p','review-info','Source checks reached their limit. More evidence may exist.'));
  if(!found.trace_id)body.append(el('p','review-info','No recall record was saved. Search again to select or review these results.'));
  if(rows.length&&found.trace_id){
    tools.append(selectedRecallPanel(found),recallReviewPanel(state.searchResults));
  }
  const details=el('details');
  details.append(el('summary','','Search details'),retrievalSummary(found));
  tools.append(details);body.append(tools);
  if(rows.length){
    const list=el('div','memory-list');list.append(...rows.map(memoryCard));body.append(list);
  }else body.append(empty('No matching memories','Try fewer words, check the selected project or change the retrieval method in Options.'));
  result.node.append(body);
  return result.node;
}
function libraryPanel(compact){
  const result=panel(compact?'Recently reviewed':'Recent entries',compact?'':'Browse up to 200 recent entries. Search also checks older reviews.');
  if(compact)result.header.append(button('View all',()=>{state.filter='active';setView('library');}));
  const body=el('div','panel-body');
  if(!compact){
    const filters=el('div','filters');
    for(const key of ['active','pending','superseded','expired','all']){
      const label={active:'Approved',pending:'Pending',superseded:'Replaced',expired:'Expired',all:'All statuses'}[key];
      const filter=button(label,()=>{state.filter=key;render();},state.filter===key?'active':'');
      filter.setAttribute('aria-pressed',String(state.filter===key));filters.append(filter);
    }
    body.append(filters,libraryTagControls());
  }
  const pending=state.filter==='pending'&&state.reviewMemories;
  const source=!compact&&pending?state.reviewMemories:memories();
  const status=compact?'active':state.filter;
  const tags=compact?[]:state.tagFilters||[];
  let rows=filterLoadedLibrary(source,status,tags,state.tagMatch||'all');
  if(compact)rows=rows.filter(m=>m.validity_state!=='scheduled');
  rows.sort((a,b)=>String(b.reviewed_at||b.created_at).localeCompare(String(a.reviewed_at||a.created_at)));
  rows=rows.slice(0,compact?4:200);
  if(tags.length)body.append(el('p','list-info',rows.length+' recent entries match the selected tags and status.'));
  if(rows.length){
    const list=el('div','memory-list');list.append(...rows.map(memoryCard));body.append(list);
  }else{
    const waiting=state.reviewMemories?.length||0,active=status==='active'&&!tags.length;
    const box=empty(active?'No reviewed memories yet':'No entries match these filters',
      active?(waiting?'Review a proposal to make it available in this project.':'Add a fact, preference or procedure, then check the source before approving it.'):
        'Change the status or clear your tag filters.');
    if(active)box.append(button(waiting?'Review proposals':'Add a memory',()=>waiting?setView('review'):$('add').click()));
    else box.append(button('Reset filters',()=>{state.filter='all';state.tagFilters=[];render();}));
    body.append(box);
  }
  result.node.append(body);return result.node;
}
function reviewPanel(){
  const pending=state.reviewMemories||memories().filter(m=>m.status==='pending');
  const result=panel('Proposed memories',pending.length?'Open a proposal to check its evidence and approve or forget it.':'');
  const body=el('div','panel-body');
  if(pending.length){
    if(pending.length===200)body.append(el('p','list-info','Showing up to 200 proposals at a time.'));
    const list=el('div','memory-list');list.append(...pending.map(memoryCard));body.append(list);
  }else body.append(empty('Review queue is clear','New proposals will appear here before they become available for recall.','✓'));
  result.node.append(body);return result.node;
}
function activityPanel(){
  const overview=state.view==='overview',result=panel('Recent searches','Search text stays hidden. A short query may still be guessable from its saved hash.');
  if(overview)result.header.append(button('View activity',()=>setView('activity')));
  const rows=[...(state.snapshot.traces||[])].sort((a,b)=>String(b.created_at).localeCompare(String(a.created_at))).slice(0,overview?3:50);
  if(!rows.length){
    result.node.append(empty('No searches yet','Search your memory library to see the results here.','↗'));
    return result.node;
  }
  const table=el('table','activity-table'),head=el('thead'),headrow=el('tr'),body=el('tbody');
  ['When','Memories found','Lookup time','Method'].forEach(title=>headrow.append(el('th','',title)));
  head.append(headrow);
  rows.forEach(trace=>{
    const tr=el('tr'),cell=el('td'),ids=trace.memory_ids||[];
    if(!ids.length)cell.textContent='No matches';
    else{
      const refs=el('details');refs.append(el('summary','',ids.length+(ids.length===1?' memory':' memories')));
      for(const id of ids){
        const memory=memories().find(item=>item.id===id);
        refs.append(button(memory?.title||'View memory',()=>showDetail(id),'related-button'));
      }
      cell.append(refs);
    }
    tr.append(el('td','',date(trace.created_at)),cell,el('td','',lookupTime(trace.elapsed_ms)),el('td','',trace.retrieval?.route||'Not recorded'));
    body.append(tr);
  });
  table.append(head,body);result.node.append(table);return result.node;
}
function workerUsePanel(){
  const result=panel('Worker memory use','Compare saved inputs with reviewed answers. We cannot tell which memories a provider read.');
  const sample=state.usage||{tasks:[]},body=el('div','panel-body task-use');
  const rows=sample.tasks.slice(0,state.view==='overview'?2:50);
  if(rows.length){
    const coverage=el('details','coverage');
    coverage.append(el('summary','',sample.tasks.length+(sample.tasks.length===1?' retained task':' retained tasks')+
      (sample.truncated?' · partial sample':'')+' · capture details'),
      el('p','muted',(sample.remembered||0)+' of '+(sample.eligible||0)+' accepted tasks have saved capture receipts. '+
        (sample.missing_receipt||0)+' missing. A receipt records an earlier write. The memory may have been forgotten since.'));
    body.append(coverage);
  }
  body.append(recallTotalsPanel());
  if(!rows.length)body.append(empty('No task evidence yet','When a worker requests project memories, its saved input and review will appear here.'));
  for(const task of rows){
    const memory=task.memory||{},feedback=memory.feedback||{},card=el('article','memory-card');
    const top=el('div','card-top');
    top.append(el('span','kind',task.imported_artifact?'Project closeout':task.worker),el('small','',date(task.created_at)));
    card.append(top,el('h3','',task.task),el('p','',task.imported_artifact?'Reviewed closeout with no worker execution.':memory.label));
    const evidence=el('details');
    const amount=memory.memory_count||0;
    evidence.append(el('summary','',amount?amount+(amount===1?' memory':' memories')+' · view evidence':'View evidence'));
    if(!task.imported_artifact){
      evidence.append(el('p','',memory.reason||'No memory request receipt.'),el('small','','Lookup time · '+lookupTime(memory.lookup_ms)));
      for(const id of memory.memory_ids||[]){
        const known=memories().find(item=>item.id===id);
        evidence.append(button(known?.title||'Inspect current memory',()=>showDetail(id),'related-button'));
      }
    }
    if(memory.retrieval){
      const details=el('details');
      details.append(el('summary','','Retrieval details'),retrievalSummary({retrieval:memory.retrieval,
        lookup_ms:memory.lookup_ms,elapsed_ms:memory.elapsed_ms,trace_id:memory.trace_id,
        trace_status:memory.trace_status,context_chars:memory.context_chars,results:memory.memory_ids||[]}));
      evidence.append(details);
    }
    evidence.append(el('p','muted','Capture receipt · '+(task.capture?.status||'missing')+
      (task.capture?.memory_count?' · '+task.capture.memory_count+' memories':'')));
    card.append(evidence);
    const rating=feedback.status==='reviewed'?feedback.rating:
      feedback.status==='not_evaluated'?'Not evaluated':feedback.status||'Not evaluated';
    const bottom=el('div','card-bottom');
    bottom.append(el('span','','Usefulness · '+rating));
    if(task.review_status==='accepted'&&memory.stage==='execution_requested'&&memory.user_id==='local'&&amount&&
      !['stale','invalid'].includes(feedback.status)){
      bottom.append(button(feedback.status==='reviewed'?'Revise usefulness review':'Review usefulness',()=>openFeedback(task)));
    }
    card.append(bottom);body.append(card);
  }
  result.node.append(body);return result.node;
}
async function openFeedback(task){
  const sequence=state.feedbackSequence=(state.feedbackSequence||0)+1;
  state.feedbackJob=task.job_id;state.feedbackProject=state.project;
  $('task-recall-review')?.remove();
  $('feedback-task').textContent=task.task;$('feedback-form').reset();$('feedback-error').textContent='';
  $('feedback-context').textContent='Loading saved evidence...';$('feedback-answer').textContent='';$('feedback-limits').textContent='';
  $('feedback-form').querySelector('[type=submit]').disabled=true;$('feedback').showModal();
  try{const evidence=await api('/api/use?project_id='+encodeURIComponent(state.feedbackProject)+'&job_id='+encodeURIComponent(task.job_id));
    if(sequence!==state.feedbackSequence||!$('feedback').open)return;
    state.feedbackSource=evidence.source_sha256;state.feedbackContext=evidence.context_binding_sha256;
    if(evidence.memory?.trace_id&&!evidence.saved_context_truncated&&!evidence.accepted_answer_truncated){
      const host=recallReviewPanel(evidence.memory,evidence);
      host.id='task-recall-review';
      $('feedback-form').before(host);
    }
    $('feedback-context').textContent=evidence.saved_context;$('feedback-answer').textContent=evidence.accepted_answer;
    $('feedback-limits').textContent=(evidence.saved_context_truncated||evidence.accepted_answer_truncated?'Evidence preview is truncated. Inspect the canonical task before rating. ':'')+'This is the saved request evidence; current library memories can later change or be forgotten.';
    $('feedback-form').querySelector('[type=submit]').disabled=Boolean(evidence.saved_context_truncated||evidence.accepted_answer_truncated);
  }catch(error){if(sequence===state.feedbackSequence&&$('feedback').open)$('feedback-error').textContent=error.message;}
}
$('feedback-form').addEventListener('submit',async event=>{
  event.preventDefault();const sequence=state.feedbackSequence,submit=event.target.querySelector('[type=submit]');submit.disabled=true;
  try{await api('/api/feedback',{project_id:state.feedbackProject,job_id:state.feedbackJob,expected_source_sha256:state.feedbackSource,expected_context_binding_sha256:state.feedbackContext,rating:$('feedback-rating').value,reviewer:$('feedback-reviewer').value,note:$('feedback-note').value});
    if(sequence!==state.feedbackSequence||!$('feedback').open)return;
    $('feedback').close();await refresh(true);notice('Usefulness review saved against the accepted answer and supplied context.');
  }catch(error){if(sequence===state.feedbackSequence&&$('feedback').open)$('feedback-error').textContent=error.message;}
  finally{if(sequence===state.feedbackSequence)submit.disabled=false;}
});
function section(title){const node=el('section','detail-section');node.append(el('h3','',title));return node;}
async function showDetail(id){try{const project=state.project;const ticket=state.detailTicket=(state.detailTicket||0)+1;const memory=await api('/api/memories/'+encodeURIComponent(id)+projectQuery());if(project!==state.project||ticket!==state.detailTicket)return;state.detail=memory;$('detail-title').textContent=memory.title||'Forgotten memory';const body=$('detail-body');body.replaceChildren();const top=el('div','card-top');top.append(el('span','kind',kinds[memory.kind]||'Memory'),el('span','pill '+memory.status,memory.status==='active'&&memory.validity_state==='scheduled'?'scheduled':memory.status));body.append(top,memoryContent({...memory,content:memory.content||'This memory’s content has been removed.'}));const tags=el('div');(memory.tags||[]).forEach(tag=>tags.append(el('span','tag',tag)));body.append(tags);if(memory.episode&&Object.values(memory.episode).some(Boolean)){const episode=section('What happened');Object.entries(memory.episode).forEach(([key,value])=>{episode.append(el('strong','',key[0].toUpperCase()+key.slice(1)),el('p','detail-content',value));});body.append(episode);}const evidence=section('Evidence & review');const dl=el('dl','metadata');const fields=[['Source',memory.source?.type==='task'?'Reviewed task '+memory.source.job_id:memory.source?.type==='memory_reference'?'Linked memory from '+memory.source.project_id:'User-provided knowledge'],['Source note',memory.source?.note||(memory.source?.type==='memory_reference'?'Selected for reuse in this project. Recall rechecks the original memory and its source.':'See the canonical reviewed task result.')],['Reviewed by',memory.reviewer||'Not reviewed'],['Review note',memory.review_note||'No approval recorded.'],['Importance',Math.round((memory.importance||0)*100)+' / 100']];fields.forEach(([key,value])=>dl.append(el('dt','',key),el('dd','',value)));evidence.append(dl);body.append(evidence);const history=el('details','detail-section');history.append(el('summary','','Timeline'));const timeline=el('div','timeline');[['Proposed',memory.created_at],['Reviewed',memory.reviewed_at],['Valid from',memory.valid_from],['Valid until',memory.valid_to]].filter(row=>row[1]).forEach(([label,value])=>{const item=el('div','timeline-item',label);item.append(el('small','',date(value)));timeline.append(item);});if(memory.superseded_by)timeline.append(el('div','timeline-item','Replaced by another approved memory.'));history.append(timeline);body.append(history);const links=memory.relations||[];const relations=el('details','detail-section');relations.append(el('summary','','Connections · '+links.length));relations.open=Boolean(links.length);if(!links.length)relations.append(el('p','muted','No connections recorded.'));else links.forEach(r=>{const other=r.source_id===memory.id?r.target_id:r.source_id;const target=memories().find(m=>m.id===other);relations.append(button((r.source_id===memory.id?r.relation.replaceAll('_',' ')+' → ':'← '+r.relation.replaceAll('_',' ')+' · ')+(target?.title||'Related memory'),()=>showDetail(other),'related-button'));if(r.evidence_note)relations.append(el('p','smalltext muted',r.evidence_note));});body.append(relations);const actions=el('div','modal-actions');if(memory.status==='pending')actions.append(button('Approve memory',()=>openAction('approve'),'primary'));if(memory.status==='active'){actions.append(button('Add connection',()=>openAction('relate')),button('Replace with newer memory',()=>openAction('supersede')));}if(memory.status!=='deleted')actions.append(button('Forget memory',()=>openAction('forget'),'danger'));body.append(actions);renderSourceCheck(body,memory,actions);$('detail').scrollTop=0;if(!$('detail').open)$('detail').showModal();}catch(e){notice(e.message,true);}}
function field(label,id,type='input',value=''){const wrap=el('label','field full',label);const input=el(type);input.id=id;input.required=true;if(type!=='select'){input.maxLength=type==='textarea'?1000:100;input.value=value;}wrap.append(input);return {wrap,input};}
function openAction(action){state.action=action;const memory=state.detail;const names={approve:'Approve memory',forget:'Forget memory',supersede:'Replace this memory',relate:'Connect memories'};$('action-title').textContent=names[action];$('action-submit').textContent=names[action];$('action-submit').className=action==='forget'?'danger':'primary';$('action-error').hidden=true;const target=$('action-fields');target.replaceChildren();const descriptions={approve:'Confirm that the evidence supports this memory and that its wording is accurate. A review note of at least 20 characters is required.',forget:'Permanently remove this memory’s content and its derived search data, connections, and recall references. This cannot be undone.',supersede:'Choose an approved replacement in this project. The old memory stays in history and stops appearing as current knowledge.',relate:'Add an explicit relationship between two approved memories in this project.'};target.append(el('p','action-help',descriptions[action]));const fields=el('div','form-grid');if(action==='supersede'||action==='relate'){const choice=field(action==='supersede'?'Newer approved memory':'Connect to','action-target','select');const first=el('option','','Choose a memory');first.value='';choice.input.append(first,...memories().filter(m=>m.status==='active'&&m.id!==memory.id).map(m=>{const option=el('option','',m.title);option.value=m.id;return option;}));fields.append(choice.wrap);if(action==='relate'){const relation=field('Relationship','action-relation','select');[['related_to','Related to'],['solves','Solves'],['depends_on','Depends on'],['supports','Supports'],['contradicts','Contradicts']].forEach(([value,label])=>{const option=el('option','',label);option.value=value;relation.input.append(option);});fields.append(relation.wrap);}}fields.append(field(action==='approve'?'Reviewer name':'Your name','action-actor','input','Local user').wrap);if(action!=='relate'){const note=field(action==='approve'?'Why is this memory supported?':'Reason','action-note','textarea');note.input.minLength=action==='approve'?20:10;fields.append(note.wrap);}target.append(fields);$('action').showModal();}
$('action-form').addEventListener('submit',async e=>{e.preventDefault();const action=state.action;$('action-submit').disabled=true;try{if(action==='inbox-accept'||action==='inbox-reject'){await submitInboxAction();return;}const data={project_id:state.project,memory_id:state.detail.id,actor:$('action-actor').value};if(action==='approve'){data.reviewer=data.actor;data.note=$('action-note').value;}else if(action!=='relate')data.reason=$('action-note').value;if(action==='supersede')data.new_id=$('action-target').value;if(action==='relate'){data.target_id=$('action-target').value;data.relation=$('action-relation').value;}await api('/api/'+action,data);$('action').close();$('detail').close();await refresh(true);notice({approve:'Memory approved and available for recall.',forget:'Memory content and its derived data have been removed.',supersede:'The newer memory is current. The previous version remains in history.',relate:'Connection saved.'}[action]);}catch(error){$('action-error').textContent=error.message;$('action-error').hidden=false;}finally{$('action-submit').disabled=false;}});
$('memory-form').addEventListener('submit',async e=>{e.preventDefault();const project=$('new-project').value.trim();const data={project_id:project,kind:$('new-kind').value,title:$('new-title').value.trim(),content:$('new-content').value.trim(),source:selectedProposalSource(),tags:$('new-tags').value.split(',').map(s=>s.trim()).filter(Boolean),importance:Number($('new-importance').value)};if(data.kind==='episode')data.episode={problem:$('episode-problem').value,action:$('episode-action').value,outcome:$('episode-outcome').value};const submit=e.target.querySelector('button[type=submit]');submit.disabled=true;try{await api('/api/memories',data);$('editor').close();e.target.reset();$('episode-fields').hidden=true;document.querySelectorAll('#episode-fields input').forEach(n=>n.required=false);if(state.project!==project){state.run='';state.cursor=0;state.pending=0;state.recallRevision=null;}state.project=project;state.jevRanking=false;state.query='';saveScope();state.view='review';await refresh(true);notice('Memory saved for review. Open it to check the evidence and approve.');}catch(error){$('editor-error').textContent=error.message;$('editor-error').hidden=false;}finally{submit.disabled=false;}});
$('new-kind').addEventListener('change',()=>{const required=$('new-kind').value==='episode';$('episode-fields').hidden=!required;document.querySelectorAll('#episode-fields input').forEach(n=>n.required=required);});
$('new-source-type').addEventListener('change',configureSourceMode);
$('load-source-tasks').addEventListener('click',loadSourceTasks);
$('new-project').addEventListener('change',()=>{sourceTaskRequest++;$('new-task').replaceChildren();if($('new-source-type').value==='task')loadSourceTasks();});
$('add').addEventListener('click',()=>{$('new-project').value=state.project;$('new-source-type').value='user';configureSourceMode();$('editor-error').hidden=true;$('editor').showModal();$('new-title').focus();});
$('refresh').addEventListener('click',()=>refresh());
$('jump-library').addEventListener('click',()=>{state.filter='active';setView('library');});
$('jump-review').addEventListener('click',()=>setView('review'));
$('jump-activity').addEventListener('click',()=>setView('activity'));
$('project').addEventListener('change',()=>{
  state.project=$('project').value;state.jevRanking=false;state.tagsOpen=false;state.filter='active';state.tagFilters=[];
  state.curator=null;recallSelection.ids.clear();disposeGraphView();graphCache=null;
  // Clear old project evidence immediately, including when the next refresh fails.
  state.snapshot={memories:[],relations:[],traces:[]};state.reviewMemories=null;state.usage=null;state.detail=null;state.usageRevision=null;
  state.run='';state.searchResults=null;state.query='';
  $('project-search').replaceChildren();
  $('view').replaceChildren(el('p','panel-body','Loading selected project…'));
  document.querySelector('.stats').hidden=true;renderNavCount($('nav-pending'),null);notice('');
  state.cursor=0;state.pending=0;state.recallRevision=null;saveScope();renderCrumbs();$('detail').close();refresh();
  if(state.inboxScope==='project'){state.inbox=null;renderNavCount($('nav-inbox'),null);loadInbox(true);}
});
document.querySelectorAll('[data-view]').forEach(n=>n.addEventListener('click',()=>setView(n.dataset.view)));
document.querySelectorAll('[data-close]').forEach(n=>n.addEventListener('click',()=>$(n.dataset.close).close()));
document.addEventListener('visibilitychange',()=>{connection();if(!document.hidden)poll();});
renderCrumbs();
refresh();
loadInbox(true);
setInterval(poll,10000);
</script></body></html>'''
PAGE = PAGE.replace('__USEFULNESS_UI_SCRIPT__', USEFULNESS_UI_SCRIPT)
PAGE = PAGE.replace('__FEATURE_SCRIPT__', FEATURE_SCRIPT).replace('__INBOX_UI_SCRIPT__', INBOX_UI_SCRIPT)
PAGE = PAGE.replace('__WORKSPACE_NAV__', static_markup('brain', 'brain', '__WORKSPACE_LEAD__')).replace('__WORKSPACE_NAV_STYLE__', THEME + STYLE + GRAPH_STYLE + USEFULNESS_STYLE)
PAGE = PAGE.replace('</script>', '\n' + MENU_SCRIPT + '\n</script>', 1)


if __name__ == '__main__':
    raise SystemExit(main())
