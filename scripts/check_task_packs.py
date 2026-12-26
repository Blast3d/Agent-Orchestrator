"""Read-only audit of the local picker. Does not start a run or contact any service."""
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from app import skill_catalog


PRODUCTION = ('video-production', 'blender-animation', 'desktop-regression')


RELAY_COPIES = {'openwhispr-relay-triage': 'openwhispr',
                'orchestrator-relay-triage': 'agent-orchestrator'}


def _phrases(text):
    """Compare instructions independent of a renamed title or trigger."""
    lines = text.splitlines()
    if lines and lines[0].strip() == '---':
        for index, line in enumerate(lines[1:160], 1):
            if line.strip() == '---':
                lines = lines[index + 1:]
                break
    body = ' '.join(line for line in lines if not line.startswith('# '))
    words = re.findall(r'[\w-]+', body.casefold())
    return set(zip(words, words[1:], words[2:], words[3:], words[4:]))


def check(root):
    """Exercise the same scoped preview path as the picker and flag duplicated guides."""
    seen, issues, scopes, packs, combined = {}, set(), {}, set(), {}
    relays, phrases = {}, {}
    for project in skill_catalog.projects(root):
        # The picker snapshot binds the contents to the same hashes used in preview.
        current, contents = skill_catalog._snapshot(root, project)
        issues.update(current['warnings'])
        entries = {}
        for pack in current['packs']:
            packs.add(pack['id'])
            for skill in pack['skills']:
                sid, sha = skill['id'], skill['sha256']
                entries[sid] = sha
                if sid in RELAY_COPIES:
                    relays[sid] = sha
                    if RELAY_COPIES[sid] != project:
                        issues.add('Relay scope mismatch: ' + project + ' / ' + sid)
                other = seen.setdefault(sha, sid)
                if other != sid and not (other in RELAY_COPIES and sid in RELAY_COPIES):
                    issues.add(f'Duplicate skill content: {other} and {sid}')
                if sha not in phrases:
                    body = _phrases(contents[sid])
                    # Ignore brief templates and common boilerplate. Flag substantial
                    # overlap for review only. Never remove either guide automatically.
                    for digest, prior in phrases.items():
                        smaller = min(len(body), len(prior))
                        if smaller >= 40 and len(body & prior) >= 0.85 * smaller:
                            issues.add(f'Review overlapping instructions: {seen[digest]} and {sid}')
                    phrases[sha] = body
        scopes[project] = len(entries)
        selections = [[sid] for sid in entries]
        if all(sid in entries for sid in PRODUCTION):
            selections.append(list(PRODUCTION))
        for selection in selections:
            try:
                loaded = skill_catalog.load_selected(
                    root, project, selection, current['manifest_sha256'],
                    {sid: entries[sid] for sid in selection})
            except (ValueError, OSError) as error:
                issues.add(f'{project} / {", ".join(selection)}: {error}')
                continue
            if len(selection) > 1:
                combined[project] = loaded['bytes']
    if len(set(relays.values())) > 1:
        issues.add('Relay project copies differ. Reconcile both discovery mirrors.')
    return {'scopes': scopes, 'packs': len(packs), 'unique_guides': len(seen),
            'mirrored_guides': int(len(relays) == 2 and len(set(relays.values())) == 1),
            'individual_previews': sum(scopes.values()), 'production_bytes': combined,
            'context_limit': skill_catalog.MAX_CONTEXT_BYTES, 'issues': sorted(issues)}


def main():
    try:
        report = check(ROOT)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return int(bool(report['issues']))


if __name__ == '__main__':
    sys.exit(main())
