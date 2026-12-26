from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
import sys

ARGUMENT_KEYS = ('args', 'arguments', 'parameters', 'input')
METADATA = frozenset({'toolAction', 'toolSummary'})
TOOLS = {
    'invoke_subagent': (frozenset({'TypeName', 'Prompt'}), frozenset({'Role'})),
    'generate_image': (frozenset({'Prompt'}), frozenset({'ImagePaths', 'ImageName', 'AspectRatio'})),
    'send_message': (frozenset({'Recipient', 'Message'}), frozenset()),
}

ALLOWED_SUBAGENT_TYPE = 'image-generator'
ALLOWED_SUFFIXES = frozenset({'.png', '.jpg', '.jpeg', '.webp'})
ASPECT_RATIOS = frozenset({
    '1:1', '2:3', '3:2', '3:4', '4:3', '4:5', '5:4', '9:16', '16:9', '21:9',
})

MAX_TEXT_LENGTH = 20000
MAX_ROLE_LENGTH = 200
MAX_IMAGE_PATHS = 8

UUID_RE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.ASCII)
IMAGE_NAME_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', re.ASCII)
DRIVE_RE = re.compile(r'[A-Za-z]:', re.ASCII)

LOG_PATH = Path(__file__).resolve().parents[1] / 'runtime' / 'antigravity-image.ndjson'

REASON_ONLY_IMAGE = 'Only image generation is available.'
REASON_BAD_ARGS = 'Tool arguments were not recognised.'
REASON_BAD_REFS = "Reference images must come from the job's reference folder."
REASON_BAD_RECIPIENT = "Messages may go only to this job's own agents."
REASON_FAIL_CLOSED = 'The image tool gate failed closed.'


def log(record):
    try:
        path = Path(LOG_PATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as output:
            output.write(json.dumps({'at': datetime.now(timezone.utc).isoformat(), **record}) + '\n')
    except Exception:
        pass


def _is_uuid(value):
    return isinstance(value, str) and UUID_RE.fullmatch(value) is not None


def _is_nonempty_text(value, max_length):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= max_length


def _to_path(value):
    if not isinstance(value, (str, os.PathLike)):
        return None
    raw = os.fspath(value)
    if not isinstance(raw, str) or not raw.strip() or '\x00' in raw:
        return None
    return Path(raw)


def _register_conversation(registry_path, conversation_id):
    if registry_path.exists():
        text = registry_path.read_text(encoding='utf-8')
        lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
        registered = {line for line in lines if _is_uuid(line)}
        if conversation_id not in registered:
            prefix = '\n' if (text and not text.endswith(('\n', '\r'))) else ''
            with registry_path.open('a', encoding='utf-8', newline='\n') as handle:
                handle.write(f'{prefix}{conversation_id}\n')
            registered.add(conversation_id)
        return registered

    registry_path.parent.mkdir(parents=True, exist_ok=True)
    with registry_path.open('a', encoding='utf-8', newline='\n') as handle:
        handle.write(f'{conversation_id}\n')
    return {conversation_id}


def _stat_is_symlink_or_reparse(st):
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, 'st_file_attributes', None)
    reparse_flag = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', None)
    return bool(attrs is not None and reparse_flag is not None and (attrs & reparse_flag))


def _is_inside(path, root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _resolve_refs_dir(refs_path):
    try:
        resolved = refs_path.resolve(strict=True)
        st = os.stat(resolved)
    except OSError:
        return None
    if not stat.S_ISDIR(st.st_mode):
        return None
    return resolved


def _is_valid_reference_path(raw_path, resolved_refs):
    if not isinstance(raw_path, str) or not raw_path or '\x00' in raw_path:
        return False
    if raw_path.startswith(('\\\\', '//', '\\/', '/\\')):
        return False
    if raw_path.endswith(('/', '\\')):
        return False

    candidate = Path(raw_path)
    if not candidate.is_absolute():
        return False
    if os.name == 'nt':
        if DRIVE_RE.fullmatch(candidate.drive) is None:
            return False
        if any(':' in part for part in candidate.parts[1:]):
            return False
    if candidate.suffix.lower() not in ALLOWED_SUFFIXES:
        return False

    try:
        resolved_target = candidate.resolve(strict=True)
    except OSError:
        return False
    if resolved_target.suffix.lower() not in ALLOWED_SUFFIXES:
        return False

    try:
        rel_resolved = resolved_target.relative_to(resolved_refs)
    except ValueError:
        return False
    if not rel_resolved.parts:
        return False

    try:
        cur_resolved = resolved_refs
        last_rel_idx = len(rel_resolved.parts) - 1
        for idx, part in enumerate(rel_resolved.parts):
            cur_resolved = cur_resolved / part
            st = os.lstat(cur_resolved)
            if _stat_is_symlink_or_reparse(st):
                return False
            if idx < last_rel_idx:
                if not stat.S_ISDIR(st.st_mode):
                    return False
            elif not stat.S_ISREG(st.st_mode):
                return False

        parts = candidate.parts
        cur = Path(parts[0])
        inside_refs = False
        reached_refs = False
        try:
            if cur.resolve(strict=True) == resolved_refs:
                inside_refs = True
                reached_refs = True
        except OSError:
            pass

        last_idx = len(parts) - 1
        for idx in range(1, len(parts)):
            part = parts[idx]
            cur = cur / part
            if inside_refs:
                if part == '..':
                    step_resolved = cur.resolve(strict=True)
                    if not _is_inside(step_resolved, resolved_refs):
                        return False
                    continue
                st = os.lstat(cur)
                if _stat_is_symlink_or_reparse(st):
                    return False
                if idx < last_idx:
                    if not stat.S_ISDIR(st.st_mode):
                        return False
                elif not stat.S_ISREG(st.st_mode):
                    return False
            else:
                try:
                    if cur.resolve(strict=True) == resolved_refs:
                        inside_refs = True
                        reached_refs = True
                except OSError:
                    pass

        if not reached_refs:
            return False
    except OSError:
        return False

    return True


def _decide_invoke_subagent(arguments, details):
    type_name = arguments['TypeName']
    if not isinstance(type_name, str) or type_name != ALLOWED_SUBAGENT_TYPE:
        return False, REASON_ONLY_IMAGE, details
    if not _is_nonempty_text(arguments['Prompt'], MAX_TEXT_LENGTH):
        return False, REASON_BAD_ARGS, details
    if 'Role' in arguments:
        role = arguments['Role']
        if not isinstance(role, str) or len(role) > MAX_ROLE_LENGTH:
            return False, REASON_BAD_ARGS, details
    return True, 'Image generator subagent call allowed.', details


def _decide_generate_image(arguments, refs_path, details):
    if not _is_nonempty_text(arguments['Prompt'], MAX_TEXT_LENGTH):
        return False, REASON_BAD_ARGS, details
    if 'ImageName' in arguments:
        image_name = arguments['ImageName']
        if not isinstance(image_name, str) or IMAGE_NAME_RE.fullmatch(image_name) is None:
            return False, REASON_BAD_ARGS, details
    if 'AspectRatio' in arguments:
        aspect_ratio = arguments['AspectRatio']
        if not isinstance(aspect_ratio, str) or aspect_ratio not in ASPECT_RATIOS:
            return False, REASON_BAD_ARGS, details
    if 'ImagePaths' in arguments:
        image_paths = arguments['ImagePaths']
        if not isinstance(image_paths, list) or len(image_paths) > MAX_IMAGE_PATHS:
            return False, REASON_BAD_ARGS, details
        if not all(isinstance(entry, str) for entry in image_paths):
            return False, REASON_BAD_ARGS, details
        if image_paths:
            resolved_refs = _resolve_refs_dir(refs_path)
            if resolved_refs is None:
                return False, REASON_BAD_REFS, details
            for entry in image_paths:
                if not _is_valid_reference_path(entry, resolved_refs):
                    return False, REASON_BAD_REFS, details
    return True, 'Image generation allowed.', details


def _decide_send_message(arguments, caller_id, registered, details):
    message = arguments['Message']
    if not isinstance(message, str) or len(message) > MAX_TEXT_LENGTH:
        return False, REASON_BAD_ARGS, details
    recipient = arguments['Recipient']
    if not _is_uuid(recipient):
        return False, REASON_BAD_RECIPIENT, details
    if not _is_uuid(caller_id) or registered is None:
        return False, REASON_BAD_RECIPIENT, details
    if recipient == caller_id or recipient not in registered:
        return False, REASON_BAD_RECIPIENT, details
    return True, 'Job agent message allowed.', details


def decide(payload, refs_dir, registry_file):
    """Return (allowed, reason, details); details never contain argument values."""
    refs_path = _to_path(refs_dir)
    registry_path = _to_path(registry_file)
    if refs_path is None or registry_path is None:
        return False, REASON_FAIL_CLOSED, {}

    caller_id = payload.get('conversationId') if isinstance(payload, dict) else None
    registered = None
    if _is_uuid(caller_id):
        try:
            registered = _register_conversation(registry_path, caller_id)
        except (OSError, UnicodeError):
            return False, REASON_FAIL_CLOSED, {}

    call = payload.get('toolCall') if isinstance(payload, dict) else None
    name = call.get('name') if isinstance(call, dict) else None
    if not isinstance(name, str) or name not in TOOLS:
        return False, REASON_ONLY_IMAGE, {'tool': name if isinstance(name, str) else None}

    found = [key for key in ARGUMENT_KEYS if isinstance(call.get(key), dict)]
    if len(found) != 1:
        call_keys = sorted(key for key in call if isinstance(key, str))[:20]
        return False, REASON_BAD_ARGS, {'tool': name, 'call_keys': call_keys}

    arguments = call[found[0]]
    if not all(isinstance(key, str) for key in arguments):
        return False, REASON_BAD_ARGS, {'tool': name}

    required, optional = TOOLS[name]
    keys = sorted(arguments)
    details = {'tool': name, 'keys': keys[:30]}
    unknown = [key for key in keys if key not in required | optional | METADATA]
    if unknown or not required <= set(keys):
        return False, REASON_BAD_ARGS, details

    if name == 'invoke_subagent':
        return _decide_invoke_subagent(arguments, details)
    if name == 'generate_image':
        return _decide_generate_image(arguments, refs_path, details)
    if name == 'send_message':
        return _decide_send_message(arguments, caller_id, registered, details)
    return False, REASON_ONLY_IMAGE, details


# Short codes let validation tell a refused reference from other denials without logging values.
REASON_CODES = {REASON_ONLY_IMAGE: 'tool', REASON_BAD_ARGS: 'arguments', REASON_BAD_REFS: 'references',
                REASON_BAD_RECIPIENT: 'recipient', REASON_FAIL_CLOSED: 'failed'}


def main():
    conversation = None
    try:
        if len(sys.argv) != 3:
            allowed, reason, details = False, REASON_FAIL_CLOSED, {}
        else:
            payload = json.load(sys.stdin)
            caller = payload.get('conversationId') if isinstance(payload, dict) else None
            conversation = caller if _is_uuid(caller) else None
            allowed, reason, details = decide(payload, sys.argv[1], sys.argv[2])
    except Exception:
        allowed, reason, details = False, REASON_FAIL_CLOSED, {}
    # The fixed fields come last, so a decision's details can never overwrite them.
    log({**details, 'decision': 'allow' if allowed else 'deny', 'conversation': conversation,
         'reason_code': 'allowed' if allowed else REASON_CODES.get(reason, 'failed')})
    print(json.dumps({'decision': 'allow' if allowed else 'deny', 'reason': reason}))


if __name__ == '__main__':
    main()
