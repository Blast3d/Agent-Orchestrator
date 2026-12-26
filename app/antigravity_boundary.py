"""Verified, fail-closed AGY supplied-text route; this is not an OS sandbox."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from paths import CONFIG
from task_store import write_json
from usage_guard import file_lock

from antigravity_models import NEON as MODEL
VALIDATION = CONFIG / 'antigravity-boundary.json'
HANDLER = Path(__file__).with_name('antigravity_deny_tools.py')
EXE = Path.home() / 'AppData/Local/agy/bin/agy.exe'
REQUIRED_CHECKS = ('mcp_denied', 'timeout_denied', 'files_denied', 'shell_denied',
                   'web_denied', 'delegation_denied', 'messaging_denied', 'scheduling_denied')
# CreateProcess accepts 32,767 UTF-16 units for the whole command line; keep headroom.
MAX_COMMAND_LINE_UNITS = 32000
PRINT_TIMEOUT_MARGIN_SECONDS = 15


def verified_models(proof):
    """A proof lists every model tier it verified; older proofs name exactly one."""
    models = proof.get('models', [proof.get('model')])
    return {model for model in models if isinstance(model, str)} if isinstance(models, list) else set()


class BoundaryHeld(ValueError):
    pass


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def boundary_error(model=MODEL):
    """Offline admission. Never create a validation record from a worker answer."""
    try:
        proof = json.loads(VALIDATION.read_text(encoding='utf-8'))
        if (type(proof.get('schema_version')) is not int or proof['schema_version'] != 1 or proof.get('status') != 'verified'
                or model not in verified_models(proof)
                or any(proof.get('checks', {}).get(key) is not True for key in REQUIRED_CHECKS)):
            return 'Antigravity tool-boundary verification is missing or incomplete.'
        for key, path in (('executable_sha256', EXE), ('handler_sha256', HANDLER),
                          ('python_sha256', Path(sys.executable))):
            if proof.get(key) != digest(path):
                return 'Antigravity executable or permission handler changed; revalidation is required.'
        for path in (HANDLER, Path(sys.executable)):
            # This Windows handler invocation was verified without shell quoting.
            if any(char.isspace() for char in str(path)):
                return 'Antigravity permission-handler paths with spaces need validation.'
    except (OSError, ValueError, TypeError, AttributeError):
        return 'Antigravity tool-boundary verification is unavailable; dispatch is held.'
    return None


def interactive_environment(env):
    env = env.copy()
    env['AGY_CLI_DISABLE_AUTO_UPDATE'] = 'true'
    for name in ('GOOGLE_GEMINI_BASE_URL', 'GOOGLE_CLOUD_PROJECT', 'GCLOUD_PROJECT',
                 'CLOUDSDK_CORE_PROJECT'):
        env.pop(name, None)
    return env


def worker_profile():
    return Path.home() / 'AppData/Local/Agent-Orchestrator/antigravity-worker-profile'


def child_environment(env):
    """Keep interactive MCP registrations outside every guarded worker CLI."""
    env = interactive_environment(env)
    profile = worker_profile()
    config = profile / '.gemini/config'
    if config.resolve() != config:
        raise BoundaryHeld('The Antigravity worker profile must be a regular local directory.')
    config.mkdir(parents=True, exist_ok=True)
    with file_lock(profile / 'initialize.lock'):
        # A new CLI profile otherwise creates a zero-byte MCP file on first launch.
        for name, defaults in [('mcp_config.json', {'mcpServers': {}}),
                               ('config.json', {'plugins': {'swarm': {'enabled': False}}})]:
            path = config / name
            if not path.exists():
                write_json(path, defaults)
    env['USERPROFILE'] = str(profile)
    env.pop('ANTIGRAVITY_APP_DATA_DIR', None)
    return env


def hook_config():
    command = Path(sys.executable).as_posix() + ' ' + HANDLER.as_posix()
    return {'orchestrator-no-tools': {'enabled': True, 'PreToolUse': [
        {'matcher': '*', 'hooks': [{'type': 'command', 'command': command, 'timeout': 5}]}]}}


def local_command_payload(payload, name):
    counters = ('input_tokens', 'output_tokens', 'thinking_tokens', 'cache_read_tokens', 'total_tokens')
    try:
        usage = payload['usage']
        if (payload.get('status') != 'SUCCESS' or type(payload.get('num_turns')) is not int
                or payload['num_turns'] != 0 or payload.get('conversation_id') != ''
                or type(payload.get('duration_seconds')) not in (int, float)
                or payload['duration_seconds'] != 0 or payload['command']['name'] != name
                or not isinstance(usage, dict) or any(key not in usage for key in counters)
                or any(type(value) not in (int, float) or value != 0 for value in usage.values())):
            raise ValueError()
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise BoundaryHeld('Antigravity did not confirm a local zero-usage inspection.') from exc


def validate_discovery(payload, hook_path, hook=None):
    local_command_payload(payload, 'hooks')
    hook = hook or hook_config()
    name = next(iter(hook))
    try:
        hooks = payload['command']['data']['hooks']
        if not isinstance(hooks, list) or len(hooks) != 1:
            raise ValueError()
        expected = hook[name]['PreToolUse'][0]['hooks'][0]
        entry = hooks[0]
        if (entry.get('name') != name or entry.get('enabled') is not True
                or Path(entry.get('source', '')).resolve() != hook_path.resolve()
                or entry.get('actions') != [{'event': 'PreToolUse', 'matcher': '*',
                    'type': 'command', 'command': expected['command'], 'timeout_seconds': 5}]):
            raise ValueError()
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as exc:
        raise BoundaryHeld('Antigravity did not load the exact verified permission hook.') from exc


def configuration_hashes():
    base = worker_profile() / '.gemini'
    return {name: digest(base / name) if (base / name).exists() else None for name in
            ('antigravity-cli/settings.json', 'config/config.json', 'config/mcp_config.json')}


def verify_prepared(work, hook=None, *, model=MODEL):
    try:
        work = Path(work)
        preflight = json.loads((work / 'antigravity-preflight.json').read_text(encoding='utf-8'))
        error = boundary_error(model)
        if (error or preflight.get('verified') is not True or preflight.get('model') != model
                or preflight.get('configuration_hashes') != configuration_hashes()
                or preflight.get('validation_sha256') != digest(VALIDATION)
                or preflight.get('executable_sha256') != digest(EXE)
                or preflight.get('handler_sha256') != digest(HANDLER)
                or preflight.get('hook_sha256') != digest(work / '.agents/hooks.json')
                or json.loads((work / '.agents/hooks.json').read_text(encoding='utf-8')) != (hook or hook_config())):
            raise BoundaryHeld(error or 'Antigravity settings changed after permission preflight.')
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        if isinstance(exc, BoundaryHeld):
            raise
        raise BoundaryHeld('Antigravity prepared permission evidence is unavailable.') from exc


def prepare(work, env, hook=None, add_dir=None, *, model=MODEL):
    """The scoped route passes its path-checking hook and the worktree as add_dir."""
    hook = hook or hook_config()
    error = boundary_error(model)
    if error:
        raise BoundaryHeld(error)
    work = Path(work).resolve()
    settings = work / '.agents'
    if settings.exists():
        raise BoundaryHeld('Antigravity needs a new isolated assignment folder.')
    settings.mkdir()
    hook_path = settings / 'hooks.json'
    write_json(hook_path, hook)
    # Do not add a real connector or initialize a newly configured global server.
    env = child_environment(env)
    global_mcp = worker_profile() / '.gemini/config/mcp_config.json'
    try:
        mcp = json.loads(global_mcp.read_text(encoding='utf-8')) if global_mcp.exists() else {}
        if not isinstance(mcp, dict) or not isinstance(mcp.get('mcpServers', {}), dict) or mcp.get('mcpServers', {}):
            raise BoundaryHeld('Antigravity global MCP configuration changed; review this route first.')
    except (OSError, ValueError) as exc:
        raise BoundaryHeld('Antigravity global MCP configuration needs review.') from exc
    config_before = configuration_hashes()
    common = [str(EXE), '--add-dir', str(work), *(['--add-dir', str(add_dir)] if add_dir else []),
              '--mode', 'accept-edits' if add_dir else 'plan', '--sandbox']
    effective = {}
    for command in ('hooks', 'config'):
        response = subprocess.run(common + ['-p', '/' + command, '--output-format', 'json',
            '--print-timeout', '30s'], cwd=work, env=env,
            capture_output=True, text=True, encoding='utf-8', timeout=40,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        try:
            payload = json.loads(response.stdout)
            if response.returncode:
                raise ValueError()
            local_command_payload(payload, command)
            if command == 'hooks':
                validate_discovery(payload, hook_path, hook)
            else:
                effective = payload['command']['data']['config']
                if (effective.get('useG1Credits') is not False
                        or effective.get('toolPermission') != 'request-review'
                        or effective.get('customModelsConfig') or effective.get('modelProvider')):
                    raise BoundaryHeld('Antigravity account or permission settings differ from the verified route.')
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            if isinstance(exc, BoundaryHeld):
                raise
            raise BoundaryHeld('Antigravity permission preflight could not be verified.') from exc
    # Check again after the CLI commands; disable auto-update only in this child.
    error = boundary_error(model)
    try:
        changed = (json.loads(hook_path.read_text(encoding='utf-8')) != hook
                   or config_before != configuration_hashes())
    except (OSError, ValueError) as exc:
        raise BoundaryHeld('Antigravity permission settings became unreadable.') from exc
    if error or changed:
        raise BoundaryHeld(error or 'Antigravity permission settings changed during preflight.')
    write_json(work / 'antigravity-preflight.json', {
        'verified': True, 'model': model, 'hook_sha256': digest(hook_path),
        'configuration_hashes': config_before, 'validation_sha256': digest(VALIDATION),
        'handler_sha256': digest(HANDLER), 'executable_sha256': digest(EXE),
        'credit_overage': False, 'permission_mode': effective['toolPermission'],
        'scope': ('scoped file tools in ' + str(add_dir)) if add_dir else 'supplied text only; all agent tool calls denied'})
    return common


def command_line_units(command):
    """UTF-16 length of the command line Windows builds from this argument list."""
    return len(subprocess.list2cmdline(command).encode('utf-16-le')) // 2


def command_for(prompt, work, env, timeout_seconds=None, hook=None, add_dir=None, *,
                model=MODEL, idle_timeout=False):
    # Supervised idle mode bounds the print process externally. A second total
    # deadline inside the CLI would cut off turns that are still progressing.
    if idle_timeout:
        print_timeout = 0
    else:
        print_timeout = (90 if timeout_seconds is None else
                         max(PRINT_TIMEOUT_MARGIN_SECONDS, int(timeout_seconds) - PRINT_TIMEOUT_MARGIN_SECONDS))
    tail = ['--output-format', 'stream-json', '--disable-slash-commands', '--model', model,
            '--print-timeout', f'{print_timeout}s', '--log-file', str(Path(work) / 'private-agy.log')]
    # The brief travels as one argument; refuse it before preparing anything.
    planned = [str(EXE), '--add-dir', str(Path(work).resolve()), *(['--add-dir', str(add_dir)] if add_dir else []),
               '--mode', 'accept-edits' if add_dir else 'plan', '--sandbox', '-p', prompt, *tail]
    if command_line_units(planned) > MAX_COMMAND_LINE_UNITS:
        raise BoundaryHeld('Antigravity supplied-text brief exceeds the Windows command-line limit; split the assignment.')
    common = prepare(work, env, hook, add_dir, model=model)
    return common + ['-p', prompt, *tail]
