"""Stable worker IDs and supported efforts shared by the picker and dispatch."""
from functools import lru_cache
import json
from pathlib import Path

from antigravity_models import NEON, CARBON

STANDARD = ('low', 'medium', 'high')
EXTENDED = (*STANDARD, 'xhigh', 'max')
ULTRA = (*EXTENDED, 'ultra')
EFFORTS = {'codex': (*ULTRA, 'persistent'), 'claude': EXTENDED, 'grok': STANDARD}

# Keep historical routes decodable even if a model disappears from the local catalog.
CODEX_MODELS = {
    'gpt-6.3-astra': EFFORTS['codex'],
    'gpt-6.2-sol': ULTRA,
    'gpt-6.2-astra': ULTRA,
    'gpt-6.1-terra': ULTRA,
    'gpt-6.1-sol': ULTRA,
    'gpt-6-astra': ULTRA,
    'gpt-6-sol': ULTRA,
    'gpt-6-luna': EXTENDED,
    'gpt-5.6-luna': EXTENDED,
}
CURRENT_CODEX = {'astra': 'gpt-6.3-astra', 'sol': 'gpt-6.2-sol'}
CODEX_REQUESTS = {**CURRENT_CODEX,
                  **{model: model for model in CODEX_MODELS}}
WORKER_MODELS = {
    'codex': CODEX_MODELS,
    'claude': {'claude-opus-5-5': EXTENDED, 'sonnet': EXTENDED, 'haiku': EXTENDED},
    'grok': {'grok-4.6': STANDARD},
    'gemini': {NEON: (None,), CARBON: (None,), 'gemini-3.8-flash-high': (None,)},
}
MODEL_NAMES = {
    **{model: f'{name.title()} {version}' for model in CODEX_MODELS
       for _, version, name in [model.split('-')]},
    'claude-opus-5-5': 'Opus 5.5', 'sonnet': 'Sonnet', 'haiku': 'Haiku',
    'grok-4.6': 'Grok 4.6', NEON: 'Neon XHigh', CARBON: 'Carbon High',
    'gemini-3.8-flash-high': 'Flash 3.8 High',
}


def supports_codex(model, effort):
    return isinstance(model, str) and effort in CODEX_MODELS.get(model, ())


@lru_cache(maxsize=2)
def _visible_codex(path, modified):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    # An older background Codex client shares the same cache. Its catalog
    # predates the worker CLI's Astra 6.3 listing and can overwrite it mid-run.
    version = data.get('client_version')
    if version and tuple(map(int, version.split('-')[0].split('.'))) < (0, 177, 1):
        return CODEX_MODELS
    return {
        row['slug']: {level['effort'] for level in row['supported_reasoning_levels']}
        for row in data['models'] if row.get('visibility') == 'list'
    }


def visible_codex():
    """Narrow the supported routes to the local CLI catalog without launching a CLI."""
    path = Path.home() / '.codex' / 'models_cache.json'
    try:
        stat = path.stat()
        if stat.st_size <= 4 * 1024 * 1024:
            return _visible_codex(path, stat.st_mtime_ns)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return CODEX_MODELS


# Team mix travels through the OpenWhispr identifier-only bridge as one string.
# Resolve by membership, never by passing untrusted model text to a CLI.
EXACT = {
    worker: {
        model.replace('.', '_') + ('-' + effort if effort else ''): (model, effort)
        for model, efforts in models.items() for effort in reversed(efforts)
    }
    for worker, models in WORKER_MODELS.items()
}
