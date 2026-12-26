"""Preview and seed new-run Team Mix decisions from attributable evidence."""

import argparse
import json
import re
import sqlite3
from pathlib import Path

import model_tiers
import team_mix
from paths import ROOT
from task_store import write_json
from usage_guard import file_lock

PROFILES = {
    'general': 'General',
    'coding': 'Coding',
    'research': 'Research and source analysis',
    'visual-analysis': 'Visual analysis',
    'image-generation': 'Image generation',
}
TIERS = ('economy', 'balanced', 'best')
DEFAULT_POLICY = {'enabled': True, 'max_shift': 8}
EVIDENCE_FILE = ROOT / 'config' / 'routing-evidence.json'
RUN_RECEIPT = 'routing-decision.json'


def _read_object(path, limit=64 * 1024):
    with Path(path).open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('Routing data exceeds its size limit')
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('Routing data must be an object')
    return value


def _settings_path(root):
    return Path(root) / 'runtime' / 'routing-policy.json'


def _validate_policy(value):
    if set(value) != set(DEFAULT_POLICY):
        raise ValueError('Routing policy needs enabled and max_shift')
    enabled, shift = value['enabled'], value['max_shift']
    if type(enabled) is not bool or type(shift) is not int or not 0 <= shift <= 15:
        raise ValueError('Routing needs a boolean enabled and a whole-number shift from 0 to 15')
    return {'enabled': enabled, 'max_shift': shift}


def read_policy(root=ROOT):
    try:
        return _validate_policy(_read_object(_settings_path(root), 4096))
    except FileNotFoundError:
        return dict(DEFAULT_POLICY)


def describe_policy(root=ROOT):
    return dict(read_policy(root), profiles=[
        {'id': key, 'label': label} for key, label in PROFILES.items()
    ])


def set_policy(root, updates):
    if not updates or set(updates) - set(DEFAULT_POLICY):
        raise ValueError('Update enabled or max_shift')
    path = _settings_path(root)
    with file_lock(path.with_suffix('.lock')):
        policy = _validate_policy(dict(read_policy(root), **updates))
        write_json(path, policy)
    return describe_policy(root)


def _classify(objective):
    words = set(re.findall(r'[a-z0-9]+', objective.lower()))
    visual = words & {'image', 'images', 'photo', 'photos', 'illustration', 'artwork',
                      'render', 'renders', 'screenshot', 'screenshots', 'chart', 'charts',
                      'video', 'footage'}
    if visual and words & {'analyze', 'analyse', 'inspect', 'interpret', 'read', 'extract', 'measure'}:
        return 'visual-analysis'
    if visual and words & {'generate', 'draw', 'illustrate', 'redraw', 'create', 'render', 'design'}:
        return 'image-generation'
    if words & {'implement', 'refactor', 'debug', 'regression', 'coding', 'codebase', 'fix', 'patch'}:
        return 'coding'
    if words & {'research', 'benchmark', 'benchmarks', 'literature', 'sources', 'compare', 'investigate'}:
        return 'research'
    return 'general'


def recommend_tier(objective, profile, *, size=None):
    words = set(re.findall(r'[a-z0-9]+', objective.lower()))
    if (size == 'large' or 'multi-file' in objective.lower()
            or words & {'architecture', 'migration', 'regression', 'debug'}):
        return 'best'
    if size == 'tiny' or words & {'typo', 'rename', 'summarize', 'formatting'}:
        return 'economy'
    if profile in ('coding', 'visual-analysis') or (profile == 'research' and 'legal' in words):
        return 'best'
    return 'balanced'


def _move_shares(baseline, scores, maximum):
    mean = sum(scores.values()) / len(scores)
    wanted = {family: baseline[family] + scores[family] - mean for family in baseline}
    current = dict(baseline)
    while True:
        up = {f: wanted[f] - current[f] for f, value in current.items()
              if value < min(team_mix.MAX_SHARE, baseline[f] + maximum)}
        down = {f: current[f] - wanted[f] for f, value in current.items()
                if value > max(team_mix.MIN_SHARE, baseline[f] - maximum)}
        if not up or not down:
            return current
        gain, lose = max(up, key=up.get), max(down, key=down.get)
        if up[gain] <= 0.5 or down[lose] <= 0.5:
            return current
        current[gain] += 1
        current[lose] -= 1


def _applicable_evidence(profile, objective, allowed):
    evidence = _read_object(EVIDENCE_FILE)['signals']
    facts = []
    for row in evidence:
        if row['profile'] != profile:
            continue
        qualifiers = row.get('qualifiers', [])
        matches = not qualifiers or any(
            re.search(r'\b' + re.escape(term) + r'\b', objective, re.I) for term in qualifiers)
        facts.append(dict(row, applicable=matches and row['model'] == allowed.get(row['family'])))
    scores = {
        family: max((row['points'] for row in facts
                     if row['family'] == family and row['applicable']), default=0)
        for family in team_mix.FAMILIES
    }
    return facts, scores


def _outcomes(root, profile):
    from routing_outcomes import summary
    try:
        return summary(root, profile)
    except (OSError, ValueError, sqlite3.Error):
        return {'status': 'unavailable', 'profile': profile, 'families': {}}


def _learning(observations, allowed):
    strong = {}
    for family, worker in team_mix.FAMILY_WORKERS.items():
        model = allowed.get(family)
        if model is None:
            continue
        models = observations.get('families', {}).get(family, {}).get('models', {})
        cohort = models.get(model, {})
        # Grok reports the verified Build ID for requests to this model.
        if not cohort and model == 'grok-4.6':
            cohort = models.get('grok-4.6-build', {})
        rate = cohort.get('quality')
        if (cohort.get('eligible') and cohort.get('worker') == worker
                and type(rate) in (float, int) and 0 <= rate <= 1):
            strong[family] = rate
    scores = dict.fromkeys(team_mix.FAMILIES, 0)
    if len(strong) >= 2:
        mean = sum(strong.values()) / len(strong)
        for family, rate in strong.items():
            scores[family] = round(6 * (rate - mean))
    return scores


def preview(root, objective, *, profile=None, run_dir=None, baseline=None, learn=True):
    if not isinstance(objective, str) or not 1 <= len(objective.strip()) <= 2000:
        raise ValueError('Use a task description from 1 to 2000 characters')
    profile = _classify(objective) if profile is None else profile
    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError('Choose a supported routing profile')
    policy = read_policy(root)
    baseline = (team_mix.read_run_mix(run_dir)['current'] if run_dir else
                team_mix.read_global(root)) if baseline is None else baseline
    base = baseline['shares']
    enabled = policy['enabled'] and profile != 'image-generation'
    tier = recommend_tier(objective, profile)
    table = model_tiers.ladders()
    tiers = dict(baseline['tiers'])
    allowed, pinned = {}, {}
    for family, worker in team_mix.FAMILY_WORKERS.items():
        saved = tiers[family]
        if saved in TIERS and enabled and profile != 'general':
            candidate = min((tier, saved), key=TIERS.index)
            if table.validation[worker][candidate][0]:
                tiers[family] = candidate
        item, (verified, _) = model_tiers.selection_for(table, worker, tiers[family])
        if verified:
            allowed[family] = item['model']
        if saved not in TIERS:
            pinned[family] = model_tiers.exact_label(**item) + ('' if verified else ' (unavailable)')
    facts, initial = _applicable_evidence(profile, objective, allowed)
    observations = (_outcomes(root, profile) if enabled and learn
                    else {'status': 'not_requested', 'families': {}})
    learned = _learning(observations, allowed)
    scores = {family: initial[family] + learned[family] for family in base}
    shares = _move_shares(base, scores, policy['max_shift']) if enabled else dict(base)
    if not policy['enabled']:
        reason = 'Adaptive routing is off. The saved Team Mix is the starting mix.'
    elif profile == 'image-generation':
        reason = 'Image generation needs a separately verified generator. Text-worker shares stay at the baseline.'
    else:
        reason = f'{PROFILES[profile]} profile. Shares use applicable published evidence and mature, reviewed model outcomes.'
    result = {
        'profile': profile, 'label': PROFILES[profile], 'tier': tier, 'tiers': tiers, 'pinned_models': pinned,
        'enabled': policy['enabled'], 'max_shift': policy['max_shift'],
        'baseline_shares': dict(base), 'shares': shares, 'tolerance': baseline['tolerance'],
        'reason': reason, 'evidence': facts,
        'observations': observations, 'learned_points': learned,
    }
    if run_dir and profile != 'image-generation':
        from team_balance import select_worker
        worker = select_worker(root, run_dir)['worker']
        if worker:
            model = model_tiers.resolve_request(worker, run_dir=run_dir, size='small')
            if model['verified']:
                result.update(worker=worker, model=model['model'], effort=model['effort'],
                              worker_tier=model['tier'])
    return result


def read_run_decision(run_dir):
    try:
        return _read_object(Path(run_dir) / RUN_RECEIPT)
    except FileNotFoundError:
        return None


def startup_mix(root, run_dir, objective, *, profile=None, created=False, learn=True):
    """Use one frozen seed per run, including when startup is retried."""
    baseline = team_mix.read_global(root)
    saved = read_run_decision(run_dir)
    if saved is None and created:
        decision = preview(root, objective[:2000], profile=profile, baseline=baseline, learn=learn)
        # The full aggregate stays in Brain. A run receipt needs only the basis for its mix.
        decision.pop('observations')
        write_json(Path(run_dir) / RUN_RECEIPT, decision)
        saved = decision
    if saved is not None:
        baseline = team_mix.apply_updates(baseline, shares=saved['shares'], tiers=saved['tiers'],
                                          tolerance=saved.get('tolerance'))
    return team_mix.init_run_mix(run_dir, baseline), saved


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('show')
    edit = commands.add_parser('set')
    edit.add_argument('--enabled', action=argparse.BooleanOptionalAction)
    edit.add_argument('--max-shift', type=int)
    trial = commands.add_parser('preview')
    trial.add_argument('--objective', required=True)
    trial.add_argument('--profile', choices=PROFILES)
    args = parser.parse_args(argv)
    if args.command == 'show':
        output = describe_policy()
    elif args.command == 'set':
        output = set_policy(ROOT, {key: value for key, value in vars(args).items()
                                  if key != 'command' and value is not None})
    else:
        output = preview(ROOT, args.objective, profile=args.profile)
    print(json.dumps(output, ensure_ascii=True))


if __name__ == '__main__':
    main()
