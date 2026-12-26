"""Task-size timing defaults and extra quiet time for sparse worker streams."""

_DEFAULTS = {
    "tiny": 120,
    "small": 450,
    "medium": 900,
    "large": 1350,
}

_MIN_OVERRIDE = 30
_MAX_OVERRIDE = 1800
LEGACY_SILENCE_SECONDS = 9 * 60
LONG_SILENCE_SECONDS = 30 * 60


def _strict_int(value):
    """Return value as int, rejecting bool, float, str and nonfinite input."""
    if isinstance(value, bool):
        raise ValueError("override must not be a boolean")
    if not isinstance(value, int):
        raise ValueError("override must be an integer")
    return value


def timeout_for_task(size, override=None):
    """Compute the configured timeout in seconds.

    size must be one of: tiny, small, medium, large. override, when given,
    must be an integer from 30 through 1800 seconds inclusive.
    """
    if not isinstance(size, str) or size not in _DEFAULTS:
        raise ValueError("unknown task size: %r" % (size,))
    if override is None:
        return _DEFAULTS[size]
    override = _strict_int(override)
    if override < _MIN_OVERRIDE or override > _MAX_OVERRIDE:
        raise ValueError("override out of range: %d" % override)
    return override


def inactivity_for_task(worker, size, override=None, *, model=None):
    window = timeout_for_task(size, override)
    # Older batch launchers pin this exact interval for every provider.
    # Keep the request in the assignment key, change only the new watchdog.
    if override == LEGACY_SILENCE_SECONDS and worker in ('gemini', 'claude', 'grok', 'codex', 'vscode-copilot'):
        return LONG_SILENCE_SECONDS
    if override is not None:
        return window
    # Neon can emit only its handshake for over nine minutes, even for a
    # short answer. This is a silence window, not a wall deadline.
    if worker == 'gemini':
        from antigravity_models import NEON
        if model == NEON:
            return LONG_SILENCE_SECONDS
    # Antigravity and Copilot can think before emitting any text. Grok's
    # verified JSON mode can stay silent until it returns its final answer.
    return max(window, {'gemini': 450, 'vscode-copilot': 450, 'grok': 900}.get(worker, 0))
