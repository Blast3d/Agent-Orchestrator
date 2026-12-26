"""Install this application's global skill and discovery registry; no model calls."""
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]

STARTUP_BEGIN = '<!-- agent-orchestrator-startup -->'
STARTUP_END = '<!-- /agent-orchestrator-startup -->'


def install_startup_hook(path, root=ROOT):
    """Keep personal instructions intact while installing a discoverable trigger."""
    path = Path(path)
    original = path.read_text(encoding='utf-8') if path.exists() else ''
    block = f'''{STARTUP_BEGIN}
## Automatic orchestration startup

Routine questions, git pull, merge, commit, push and other small tasks stay with
the current agent unless the user requests orchestration. Before automatically
starting substantial coding, research or multi-agent work, check
`python "{root / 'orchestrator.py'}" automatic status`. Off is the default.
If disabled, unavailable or unreadable, work directly without starting a run,
dispatching workers or doing orchestration bookkeeping.

For enabled work use the installed `multi-model-orchestrator` skill and
`python "{root / 'orchestrator.py'}" start --automatic` with workspace, name,
objective and your own `--lead` identity. A disabled result means work directly.
An explicit manual run uses `start` without that flag. Check `lead selected` for
the new-run choice (Claude, ASTRA, Sol, Neon or Carbon) and the 5% runner-up.
Mention a mismatch once and keep the actual owner. Fable remains paused.

Existing runs retain their requirements when the switch changes. Follow
`{root / 'docs/startup-and-closeout.md'}`. Resume only the exact run, owner,
session and generation. Read the operating guide and scoped Brain recall
before assignments. Reload startup after a generation change. Include the
worker guide and authorized recall in each native assignment.

Plan cross-family work before native helpers. Every non-lead family needs
accepted work. Use the recorded policy and user’s team mix. Follow the guarded
dispatcher, CLI update checks and content and spending permissions. Review the
work and verify capture, contribution ledger, map and closeout. Keep unmet
requirements held.
{STARTUP_END}'''
    if STARTUP_BEGIN in original or STARTUP_END in original:
        if original.count(STARTUP_BEGIN) != 1 or original.count(STARTUP_END) != 1:
            raise ValueError('Startup instruction markers are ambiguous; preserve personal instructions')
        begin, end = original.index(STARTUP_BEGIN), original.index(STARTUP_END) + len(STARTUP_END)
        if end <= begin:
            raise ValueError('Startup instruction markers are out of order')
        updated = original[:begin] + block + original[end:]
    else:
        updated = original + ('\n\n' if original else '') + block + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    if original != updated:
        path.write_text(updated, encoding='utf-8')


def install_orchestrator_skill_mirrors(root=ROOT, home=None):
    """All discoverable providers receive the same maintained guide, verbatim."""
    home = Path(home) if home is not None else Path.home()
    source = Path(root) / 'skills/multi-model-orchestrator'
    destinations = [home / profile / 'skills/multi-model-orchestrator'
                    for profile in ('.codex', '.claude', '.agents')]
    for destination in destinations:
        shutil.copytree(source, destination, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__'))
    return destinations


def install_takeover_mirrors(root=ROOT, home=None):
    home = Path(home) if home is not None else Path.home()
    for profile in ('.claude', '.agents'):
        target = home / profile / 'skills/orchestrator-takeover'
        # Only Claude installs this command by default. Preserve existing discovery scopes.
        if profile == '.claude' or (target / 'SKILL.md').is_file():
            shutil.copytree(Path(root) / 'skills/orchestrator-takeover', target,
                            dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__'))


def install_task_skills(root=ROOT, home=None):
    """Publish small task guides only. This never installs MCPs or starts a provider."""
    home = Path(home) if home is not None else Path.home()
    for name in ('video-production', 'desktop-regression', 'blender-animation'):
        source = Path(root) / 'skills' / name / 'SKILL.md'
        for profile in ('.agents', '.claude', '.codex'):
            target = home / profile / 'skills' / name
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target / 'SKILL.md')


def install():
    install_task_skills()
    install_orchestrator_skill_mirrors()
    install_takeover_mirrors()
    # A connected ChatGPT dot (Relay) reaches this PC through local Codex threads.
    shutil.copytree(ROOT / 'skills/relay-bridge', Path.home() / '.codex/skills/relay-bridge', dirs_exist_ok=True)
    registry = json.loads((ROOT / 'config/workers.json').read_text(encoding='utf-8'))
    (Path.home() / '.codex/model-workers.json').write_text(json.dumps(registry, indent=2) + '\n', encoding='utf-8')
    install_startup_hook(Path.home() / '.codex/AGENTS.md')
    install_startup_hook(Path.home() / '.claude/CLAUDE.md')
    return {'global_skill_installed': True, 'agents_skill_installed': True, 'claude_takeover_installed': True,
            'registry_updated': True, 'codex_startup_hook': True, 'claude_startup_hook': True}

if __name__ == '__main__':
    print(json.dumps(install()))
