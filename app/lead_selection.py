"""The user's lead-orchestrator switch for Claude, Codex and Antigravity.

The switch chooses who leads new runs and who is the runner-up at the
5-percent handoff. It never moves an existing run: live leadership changes only
through the ownership-checked `lead prepare`/`lead claim` commands.
"""
import json
import re

from paths import ROOT
from worker_models import CURRENT_CODEX
from antigravity_models import MODELS as GOOGLE_MODELS
from task_store import timestamp, write_json
from usage_guard import file_lock

# The Claude slot keeps its legacy `fable` owner key; the model comes from the
# coordinator policy (`backup_model`) and honors paused model families.
LEADS = {
    'astra': {'owner': 'astra', 'label': 'ASTRA', 'app': 'Codex', 'quota_worker': 'codex',
              'model': CURRENT_CODEX['astra'], 'model_label': 'GPT-6.3-Astra'},
    'sol': {'owner': 'sol', 'label': 'Sol', 'app': 'Codex', 'quota_worker': 'codex',
            'model': CURRENT_CODEX['sol'], 'model_label': 'GPT-6.2-Sol'},
    'claude': {'owner': 'fable', 'label': 'Claude', 'app': 'Claude Code', 'quota_worker': 'claude',
               'model': None, 'model_label': None},
    **{key: {'owner': key, 'label': key.title(), 'app': 'Antigravity', 'quota_worker': 'gemini',
             'model': model, 'model_label': label} for key, (model, label) in GOOGLE_MODELS.items()},
}
DEFAULT_LEAD = 'astra'
# Models the Claude lead slot can use, in picker order. They share one owner key,
# so changing the model never changes who owns a run.
CLAUDE_LEAD_MODELS = ('claude-opus-5-6', 'claude-sonnet-5-6', 'claude-opus-5-5')
CODEX_LEADS = ('astra', 'sol')


def lead_for_owner(owner):
    for lead, option in LEADS.items():
        if option['owner'] == owner:
            return lead
    raise ValueError('Unknown coordinator owner')


def _config_path():
    return ROOT / 'config/workers.json'


def _read():
    path = _config_path()
    try:
        config = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('Lead selection settings could not be read') from exc
    if not isinstance(config, dict):
        raise ValueError('Lead selection settings must contain an object')
    handoff = config.get('coordinator_handoff', {})
    if not isinstance(handoff, dict):
        raise ValueError('Coordinator handoff settings must be an object')
    return config, handoff


def _claude_model_label(model):
    """claude-opus-5-5 -> Opus 5.5; aliases such as opus -> Opus."""
    base = model.lower().split('[', 1)[0].removeprefix('claude-')
    match = re.fullmatch(r'([a-z]+)((?:-\d+)*)(?:-\d{8})?', base)
    if not match:
        return model
    version = '.'.join(match[2].strip('-').split('-')) if match[2] else ''
    return (match[1].title() + ' ' + version).strip()


def _claude_choices(current):
    """Selectable Claude lead models; a configured model outside the list stays visible."""
    from claude_models import select_model
    rows = []
    for model in dict.fromkeys((*CLAUDE_LEAD_MODELS, *([current] if current else []))):
        row = {'model': model, 'model_label': _claude_model_label(model), 'available': True}
        try:
            select_model('coordinator', model)
        except ValueError as exc:
            row.update(available=False, reason=str(exc))
        rows.append(row)
    return rows


def _options():
    from claude_models import select_model
    options = []
    for lead, option in LEADS.items():
        option = dict(option, id=lead)
        if lead == 'claude':
            try:
                option['model'] = select_model('coordinator')
                option['model_label'] = _claude_model_label(option['model'])
                option['available'] = True
            except ValueError as exc:
                option.update(model=None, model_label='unavailable', available=False, reason=str(exc))
            option['models'] = _claude_choices(option['model'])
        elif lead in GOOGLE_MODELS:
            from antigravity_boundary import EXE
            option['available'] = EXE.is_file()
            if not option['available']:
                option['reason'] = 'Install the Antigravity CLI to select this lead.'
        else:
            option['available'] = True
        option['display'] = option['label'] + ' (' + option['app'] + ' · ' + str(option['model_label']) + ')'
        options.append(option)
    return options


def _state(handoff):
    lead = handoff.get('lead')
    lead = lead if lead in LEADS else DEFAULT_LEAD
    codex = handoff.get('codex_lead')
    codex = codex if codex in CODEX_LEADS else (lead if lead in CODEX_LEADS else DEFAULT_LEAD)
    # A Google or Codex lead hands off to Claude. Claude returns to the
    # most recently selected non-Claude lead, including a saved Google choice.
    alternate = handoff.get('alternate_lead', codex)
    if alternate not in LEADS or alternate == 'claude':
        alternate = codex
    runner_up = alternate if lead == 'claude' else 'claude'
    return lead, codex, runner_up


def describe():
    """Read-only summary for the CLI, viewer and startup packets."""
    _, handoff = _read()
    lead, codex, runner_up = _state(handoff)
    alternate = handoff.get('alternate_lead', codex)
    if alternate not in LEADS or alternate == 'claude':
        alternate = codex
    return {'lead': lead, 'owner': LEADS[lead]['owner'], 'runner_up': runner_up,
            'alternate_lead': alternate,
            'runner_up_owner': LEADS[runner_up]['owner'], 'codex_lead': codex,
            'selected_at': handoff.get('lead_selected_at'), 'options': _options(),
            'applies_to': 'new runs and the runner-up handoff target; existing runs change only through lead prepare/claim',
            'model_calls': 0}


def select_lead(choice, model=None):
    """Persist the switch atomically; other configuration fields are preserved.

    `model` picks the Claude lead's model. It also applies when Claude is the runner-up.
    """
    if not isinstance(choice, str) or choice not in LEADS:
        raise ValueError('Choose a registered lead: ' + ', '.join(LEADS))
    if model is not None and (choice != 'claude' or model not in CLAUDE_LEAD_MODELS):
        raise ValueError('Only the Claude lead takes a model: ' + ', '.join(CLAUDE_LEAD_MODELS))
    if choice in GOOGLE_MODELS:
        from antigravity_models import require_available
        require_available(LEADS[choice]['model'])
    if choice == 'claude':
        from claude_models import select_model
        select_model('coordinator', model)  # Refuse a paused or invalid Claude coordinator model.
    path = _config_path()
    with file_lock(path.with_name(path.name + '.lock')):
        config, handoff = _read()
        handoff = dict(handoff, lead=choice, lead_selected_at=timestamp())
        if choice in CODEX_LEADS:
            handoff['codex_lead'] = choice
        if choice != 'claude':
            handoff['alternate_lead'] = choice
        if model is not None:
            handoff.update(backup_model=model, backup_display_name='Claude ' + _claude_model_label(model))
        config['coordinator_handoff'] = handoff
        write_json(path, config)
    return describe()


def run_owner(lead=None):
    """Owner key for a new run: an explicit lead, else the switch."""
    if lead is None:
        lead = describe()['lead']
    if lead not in LEADS:
        raise ValueError('Choose a registered run lead: ' + ', '.join(LEADS))
    return LEADS[lead]['owner']
