"""Project-scoped stdio bridge for Antigravity, OpenWhispr and the Orchestrator."""
from http.client import HTTPConnection
import json
from pathlib import Path
import sys

import lead_selection
import relay_bridge
import relay_mcp
import team_mix
from paths import ROOT

SERVER = {'name': 'openwhispr-orchestrator', 'version': '1.0.0'}
INSTRUCTIONS = ('Use the exact run ID selected by the user. Read an OpenWhispr note only when '
                'the user supplies its ID for this task. Save a note only at the user\'s request.')


def tool(name, description, properties=None, required=(), read_only=True):
    return {'name': name, 'description': description,
            'inputSchema': {'type': 'object', 'properties': properties or {}, 'required': list(required),
                            'additionalProperties': False},
            'annotations': {'readOnlyHint': read_only, 'destructiveHint': False, 'idempotentHint': read_only,
                            'openWorldHint': False}}


TOOLS = [
    tool('orchestrator_models', 'Read the selected lead, model IDs, helper tiers and team shares.'),
    tool('orchestrator_run_status', 'Read the exact selected run, checkpoint and lead usage monitor.',
         {'run_id': relay_mcp.RUN_ID}, ('run_id',)),
    tool('orchestrator_helper_team', 'Run a large-job helper plan already saved by the lead in this run. '
         'Only the lead selects children in selected_children. The named parent synthesizes their results.',
         {'run_id': relay_mcp.RUN_ID, 'plan_id': {'type': 'string', 'minLength': 1, 'maxLength': 48}},
         ('run_id', 'plan_id'), False),
    tool('orchestrator_helper_status', 'Read a submitted helper team and its finished synthesis.',
         {'run_id': relay_mcp.RUN_ID, 'plan_id': {'type': 'string', 'minLength': 1, 'maxLength': 48}},
         ('run_id', 'plan_id')),
    tool('openwhispr_status', 'Check the running local OpenWhispr desktop connection.'),
    tool('openwhispr_note', 'Read the OpenWhispr note explicitly selected by the user.',
         {'id': {'type': 'integer', 'minimum': 1, 'maximum': 9007199254740991}}, ('id',)),
    tool('openwhispr_save_note', 'Create a note in the running OpenWhispr desktop app.',
         {'title': {'type': 'string', 'minLength': 1, 'maxLength': 200},
          'content': {'type': 'string', 'minLength': 1, 'maxLength': 32768}}, ('title', 'content'), False),
]


def desktop(path, body=None):
    descriptor = json.loads((Path.home() / '.openwhispr/cli-bridge.json').read_text(encoding='utf-8'))
    port, token = descriptor.get('port'), descriptor.get('token')
    if (descriptor.get('version') != 1 or type(port) is not int or not 8200 <= port <= 8219
            or not isinstance(token, str) or len(token) != 64 or any(c not in '0123456789abcdef' for c in token)):
        raise ValueError('OpenWhispr desktop connection is unavailable.')
    connection = HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        connection.request('POST' if body else 'GET', path, json.dumps(body).encode() if body else None,
                           {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise ValueError(f'OpenWhispr returned HTTP {response.status}.')
        data = response.read(512 * 1024 + 1)
        if len(data) > 512 * 1024:
            raise ValueError('OpenWhispr response exceeds 512 KiB.')
        return json.loads(data)['data']
    finally:
        connection.close()


def call_tool(name, arguments, workspaces):
    definition = next((item for item in TOOLS if item['name'] == name), None)
    if definition is None:
        raise ValueError('Unknown tool')
    args = relay_mcp.validated(definition, {} if arguments is None else arguments)
    if name == 'orchestrator_models':
        return {'lead': lead_selection.describe(), 'team': team_mix.describe()}
    if name == 'orchestrator_run_status':
        from coordinator_handoff import Coordinator
        from lead_usage_monitor import status_for
        result = relay_bridge.run_status(args['run_id'], workspaces)
        try:
            coordinator = Coordinator(result['path'])
            monitor = status_for(coordinator, coordinator.read())
        except (OSError, ValueError):
            monitor = None
        return dict(result, lead_usage_monitor=monitor)
    if name in ('orchestrator_helper_team', 'orchestrator_helper_status'):
        from coordinator_handoff import read_object
        from helper_team import identifier, start_team
        _, run = relay_bridge._find_run(args['run_id'], workspaces)
        key = identifier(args['plan_id'])
        if name == 'orchestrator_helper_status':
            folder = run / 'helper-teams' / key
            file = folder / 'team-result.json'
            if not file.exists():
                file = folder / 'status.json'
            if file.resolve() != file or not file.is_file():
                raise ValueError('No helper-team status is available.')
            return read_object(file)
        plan_file = run / 'helper-plans' / (key + '.json')
        if plan_file.resolve() != plan_file or not plan_file.is_file():
            raise ValueError('No matching helper plan is available in this run.')
        plan = read_object(plan_file)
        if plan.get('id') != key:
            raise ValueError('The saved helper plan ID does not match its filename.')
        return start_team(run, plan)
    if name == 'openwhispr_status':
        return desktop('/v1/health')
    if name == 'openwhispr_note':
        return desktop('/v1/notes/' + str(args['id']))
    note = desktop('/v1/notes/create', args)
    return {'id': note['id'], 'title': note.get('title')}


if __name__ == '__main__':
    relay_mcp.serve(sys.stdin.buffer, sys.stdout.buffer, [ROOT, Path.home() / 'openwhispr'],
                    server=SERVER, instructions=INSTRUCTIONS, tools=TOOLS, dispatch=call_tool)
