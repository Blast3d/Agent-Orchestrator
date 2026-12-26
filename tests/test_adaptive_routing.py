import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import adaptive_routing as routing
from brain_store import BrainStore
from coordinator_handoff import Coordinator
import model_tiers
from orchestration_lifecycle import start_run
import team_mix


class AdaptiveRoutingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        tiers = model_tiers.Ladders(
            model_tiers.DEFAULT_LADDERS, [],
            {worker: dict.fromkeys(model_tiers.TIERS, (True, None))
             for worker in team_mix.FAMILY_WORKERS.values()})
        patcher = patch.object(model_tiers, 'ladders', return_value=tiers)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_profiles_use_source_backed_bounded_shares(self):
        examples = (
            ('Debug a multi-file regression', 'coding'),
            ('Research planning law and compare the sources', 'research'),
            ('Inspect the charts in these screenshots', 'visual-analysis'),
            ('Generate an illustration', 'image-generation'),
            ('Prepare the next agenda', 'general'),
        )
        for objective, expected in examples:
            with self.subTest(objective=objective):
                result = routing.preview(self.root, objective)
                self.assertEqual(expected, result['profile'])
                self.assertEqual(sum(result['shares'].values()), 100)
                self.assertTrue(all(abs(value - result['baseline_shares'][family]) <= 8
                                    for family, value in result['shares'].items()))
                self.assertFalse(team_mix.global_path(self.root).exists())
                self.assertFalse((self.root / 'runtime' / 'routing-policy.json').exists())
        code = routing.preview(self.root, examples[0][0])
        self.assertGreater(code['shares']['Anthropic'], 25)
        # The published coding result is for 6.2, not 6.3.
        self.assertFalse(next(row for row in code['evidence']
                              if row['model'] == 'gpt-6.2-astra')['applicable'])
        self.assertFalse(next(row for row in code['evidence'] if row['id'] == 'terminal-bench-grok')['applicable'])
        image = routing.preview(self.root, examples[3][0])
        self.assertEqual(image['shares'], image['baseline_shares'])
        generic = routing.preview(self.root, 'Research options for the weekend')
        self.assertEqual(generic['shares'], generic['baseline_shares'])
        scoped = routing.preview(self.root, 'Research legal sources and compare case law')
        self.assertGreater(scoped['shares']['Google'], 25)

    def test_rounding_and_limits_preserve_four_eligible_shares(self):
        base = {f: 25 for f in team_mix.FAMILIES}
        half = dict(zip(team_mix.FAMILIES, (1, 1, 0, 0)))
        self.assertEqual(routing._move_shares(base, half, 8), base)
        uneven = dict(zip(team_mix.FAMILIES, (85, 5, 5, 5)))
        scores = dict(zip(team_mix.FAMILIES, (0, 20, 10, -20)))
        targets = routing._move_shares(uneven, scores, 4)
        self.assertEqual(sum(targets.values()), 100)
        self.assertTrue(all(5 <= n <= 85 and abs(n - uneven[f]) <= 4 for f, n in targets.items()))

    def test_exact_choices_bypass_adaptive_lowering_and_freeze_once(self):
        from worker_models import CODEX_MODELS
        run = self.root / 'example'
        run.mkdir()
        key = 'gpt-6_3-astra-ultra'
        with patch('model_tiers.visible_codex', return_value=CODEX_MODELS):
            team_mix.update_global(self.root, tiers={'OpenAI': key})
            with patch.object(routing, 'recommend_tier', return_value='economy'):
                mix, route = routing.startup_mix(self.root, run, 'Debug code', created=True, learn=False)
            self.assertEqual(route['pinned_models']['OpenAI'], 'Astra 6.3 · Ultra')
            self.assertEqual(mix['current']['tiers']['OpenAI'], key)
            self.assertEqual(mix['current']['tiers']['Anthropic'], 'economy')
            team_mix.update_global(self.root, tiers={'OpenAI': 'balanced'})
            resumed, _ = routing.startup_mix(self.root, run, 'Debug code', learn=False)
            self.assertEqual(resumed, mix)
            self.assertEqual(model_tiers.resolve_request('codex', run_dir=run)['effort'], 'ultra')
            self.assertEqual(model_tiers.resolve_request('codex', 'economy', run_dir=run)['effort'], 'low')

    def test_adaptive_tier_respects_saved_ceiling(self):
        baseline = team_mix.read_global(self.root)
        baseline = team_mix.apply_updates(baseline, tiers={'Anthropic': 'economy'})
        route = routing.preview(self.root, 'Debug a multi-file regression', baseline=baseline)
        self.assertEqual(route['tiers']['Anthropic'], 'economy')
        self.assertEqual(route['tiers']['OpenAI'], 'best')
        self.assertFalse(next(row for row in route['evidence'] if row['id'] == 'terminal-bench-opus')['applicable'])

    def test_learning_uses_matching_mature_model_and_worker(self):
        def cohort(model, worker, rate, eligible=True):
            return {'models': {model: {'worker': worker, 'quality': rate, 'eligible': eligible}}}
        observations = {'families': {
            'OpenAI': cohort('gpt-6.3-astra', 'codex', 1),
            'Anthropic': cohort('claude-opus-5-5', 'claude', 0.25),
            'Google': cohort('gemini-4-neon-xhigh', 'vscode-copilot', 1),
            'xAI': cohort('grok-4.6-build', 'grok', 0.5, False),
        }}
        with patch.object(routing, '_outcomes', return_value=observations):
            learned = routing.preview(self.root, 'Debug the dispatcher')['learned_points']
        self.assertGreater(learned['OpenAI'], 0)
        self.assertLess(learned['Anthropic'], 0)
        self.assertEqual((learned['Google'], learned['xAI']), (0, 0))

    def test_new_run_freezes_mix_and_shares_only_reviewed_global_guidance(self):
        brain = BrainStore(self.root)
        row = brain.propose({
            'project_id': 'universal-routing', 'kind': 'procedure',
            'title': 'Coding trial guidance', 'content': 'Coding route seed example.',
            'tags': ['coding'], 'source': {'type': 'user', 'note': 'Fixture'},
        })
        brain.approve(row['id'], 'Test reviewer', 'Verified fixture scope and source')
        packet = start_run(workspace=self.root, name='coding', objective='Debug a coding regression',
                           project='project-a', lead='astra', root=self.root)
        self.assertEqual(packet['adaptive_routing']['profile'], 'coding')
        self.assertEqual(packet['project_memory']['results'], [])
        self.assertEqual([row['project_id'] for row in packet['shared_memory']['results']],
                         ['universal-routing'])
        self.assertEqual(packet['provider_calls'], 0)
        run = Path(packet['run'])
        self.assertEqual(team_mix.read_run_mix(run)['current']['shares'], packet['adaptive_routing']['shares'])
        routing.set_policy(self.root, {'enabled': False})
        state = Coordinator(run).read()
        resumed = start_run(run=run, root=self.root, no_memory=True,
                            **{key: state[key] for key in ('owner', 'session', 'generation')})
        self.assertNotIn('shared_memory', resumed)
        self.assertEqual(resumed['team_mix'], packet['team_mix'])
        next_run = start_run(workspace=self.root, name='fresh', objective='Debug code',
                             routing_profile='research', no_memory=True,
                             project='other', lead='astra', root=self.root)
        self.assertEqual('research', next_run['adaptive_routing']['profile'])
        self.assertEqual(next_run['team_mix']['shares'], team_mix.PRESETS['balanced'])
        self.assertEqual(len(json.loads((run / routing.RUN_RECEIPT).read_text())['evidence']), 5)

    def test_invalid_settings_cannot_replace_saved_preferences(self):
        routing.set_policy(self.root, {'max_shift': 3})
        for invalid in ({'max_shift': True}, {'max_shift': 16}, {'unknown': False}):
            with self.assertRaises(ValueError):
                routing.set_policy(self.root, invalid)
        self.assertEqual(routing.read_policy(self.root), {'enabled': True, 'max_shift': 3})


if __name__ == '__main__':
    unittest.main()
