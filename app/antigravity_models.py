"""Antigravity model IDs from the signed-in CLI catalog."""
import subprocess

NEON = 'gemini-4-neon-xhigh'
CARBON = 'gemini-4-carbon-high'
MODELS = {'neon': (NEON, 'Gemini 4 Neon XHigh'), 'carbon': (CARBON, 'Gemini 4 Carbon High')}


def account_models():
    from antigravity_boundary import EXE, interactive_environment
    from dispatch_worker import worker_environment
    try:
        result = subprocess.run([str(EXE), 'models'], env=interactive_environment(worker_environment()),
                                capture_output=True, text=True, encoding='utf-8', timeout=20,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError('The signed-in Antigravity model catalog is unavailable.') from exc
    if result.returncode:
        raise ValueError('Antigravity could not read the signed-in model list.')
    return {line.split('\t', 1)[0].strip() for line in result.stdout.splitlines() if '\t' in line}


def require_available(model):
    if model not in account_models():
        raise ValueError(f'Antigravity does not offer {model} for this account.')
