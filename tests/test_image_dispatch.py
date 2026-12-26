"""Dispatcher image mode: admission, staging, the Codex command and image collection.

No real provider runs; invoke_cloud is replaced by a fake that writes the image
where the real CLI would.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

import codex_worker
import dispatch_worker as dispatcher
import image_routes
from task_store import TaskStore

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64
THREAD = '01a253fc-0000-7000-8000-000000000001'


class ImageDispatchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.reference = self.root / 'headshot.png'
        self.reference.write_bytes(PNG)
        self.prompt = self.root / 'prompt.txt'
        self.prompt.write_text('Draw reference image 1 as a pencil sketch, 16:9.', encoding='utf-8')
        self.store = TaskStore(self.root / 'tasks')
        self.guard = Mock()
        self.guard.refresh.side_effect = lambda provider: {provider: {'ok': True}}
        self.guard.check.return_value = {'allowed': True, 'reservation_id': 'reservation-test'}
        self.factory = Mock(return_value=self.guard)
        self.codex_home = self.root / 'codex-home'
        self.args = argparse.Namespace(worker='codex', prompt_file=self.prompt, output=self.root / 'answer.json',
                                       task='Image task', size='small', image_task=True,
                                       image_ref=[self.reference], codex_model='astra')
        self.invoke = Mock(side_effect=self.provider_makes_image)
        for item in (patch.object(dispatcher, 'ensure_directories'),
                     patch.object(dispatcher, 'invoke_cloud', self.invoke),
                     patch.object(dispatcher, 'cloud_command', return_value=([sys.executable], 'brief')),
                     patch.object(codex_worker, 'plan_signin', return_value=True),
                     patch.object(codex_worker, 'executable', return_value=sys.executable),
                     patch.dict(os.environ, {'CODEX_HOME': str(self.codex_home)})):
            item.start()
            self.addCleanup(item.stop)

    def provider_makes_image(self, command, stdin, work, env, **options):
        folder = Path(env['CODEX_HOME']) / 'generated_images' / THREAD
        folder.mkdir(parents=True)
        (folder / 'exec-1.png').write_bytes(PNG)
        payload = {'result': 'Made one image.', 'thread_id': THREAD, 'usage': {'input_tokens': 1}}
        return subprocess.CompletedProcess(command, 0, json.dumps(payload), '')

    def run_task(self):
        return dispatcher.dispatch(self.args, guard_factory=self.factory, store=self.store,
                                   workspaces=self.root / 'workspaces')

    def test_held_without_a_current_proof_and_nothing_staged(self):
        with patch.object(image_routes, 'proof_error', return_value='Image route validation for codex is missing.'):
            result = self.run_task()
        self.assertEqual(result['status'], 'held')
        self.assertIn('validation', result['reason'])
        self.invoke.assert_not_called()
        self.factory.assert_not_called()
        self.assertFalse((self.root / 'workspaces').exists())
        self.assertEqual(result['image']['references'][0]['sha256'], hashlib.sha256(PNG).hexdigest())

    def test_a_brief_naming_a_local_path_is_held_before_quota(self):
        self.prompt.write_text('Use C:\\Users\\x\\Pictures\\her.png as the face.', encoding='utf-8')
        with patch.object(image_routes, 'proof_error', return_value=None):
            result = self.run_task()
        self.assertEqual(result['status'], 'held')
        self.assertIn('filesystem location', result['reason'])
        self.invoke.assert_not_called()
        self.guard.check.assert_not_called()

    def test_image_is_collected_and_only_image_features_are_enabled(self):
        with patch.object(image_routes, 'proof_error', return_value=None):
            result = self.run_task()
        self.assertEqual(result['status'], 'awaiting_review', result.get('error') or result.get('reason'))
        command, stdin = self.invoke.call_args.args[0], self.invoke.call_args.args[1]
        staged = result['image']['staged'][0]['path']
        self.assertEqual(Path(staged).read_bytes(), PNG)
        self.assertEqual(command[-3:], ['-i', staged, '-'])
        def disabled(items):
            return {items[i + 1] for i in range(len(items) - 1) if items[i] == '--disable'}
        base = codex_worker.command_for(sys.executable, Path(staged).parent.parent, 'gpt-6-astra')
        self.assertEqual(disabled(command), disabled(base) - {'image_generation', 'code_mode_host'})
        self.assertIn('shell_tool', disabled(command))
        self.assertTrue(stdin.startswith(image_routes.PREFIX))
        self.assertIn(staged, stdin)
        self.assertEqual(self.invoke.call_args.kwargs['protocol'], 'codex')
        images = result['image']['images']
        self.assertEqual(len(images), 1)
        self.assertTrue(Path(images[0]['file']).is_relative_to(self.store.root))
        self.assertEqual(Path(images[0]['file']).name, '01.png')
        self.assertTrue(result['execution_configuration']['image_tool'])
        self.assertEqual(result['memory_policy'], 'disabled')

    def test_a_named_assignment_records_its_references_and_is_reused(self):
        self.args.project, self.args.assignment_id = 'storyboard', 'look-test-shot-01'
        with patch.object(image_routes, 'proof_error', return_value=None):
            first = self.run_task()
            self.assertEqual(first['status'], 'awaiting_review', first.get('error') or first.get('reason'))
            again = self.run_task()
        self.assertEqual(again['job_id'], first['job_id'])
        self.assertEqual(self.invoke.call_count, 1)
        # The contract binds the references' hashes, so a changed reference is different work.
        self.reference.write_bytes(PNG + b'other')
        with patch.object(image_routes, 'proof_error', return_value=None):
            changed = self.run_task()
        self.assertEqual(changed['status'], 'held')
        self.assertIn('different contract', changed['reason'])
        self.assertEqual(self.invoke.call_count, 1)

    def test_a_fallback_plan_binds_the_image_references(self):
        import task_handoff
        args = argparse.Namespace(**dict(vars(self.args), project='storyboard', assignment_id='look-test-shot-01',
                                         fallback_worker=['gemini'], category='design', no_memory=True))
        _, _, contract, _ = task_handoff._configuration(args, None)
        self.assertEqual(contract['image'], {'references': [
            {'path': str(self.reference.resolve()), 'sha256': hashlib.sha256(PNG).hexdigest()}]})

    def test_a_fallback_plan_refuses_a_bad_or_excess_reference_before_planning(self):
        import task_handoff
        bad = self.reference.with_name('notes.txt')
        bad.write_text('not an image', encoding='utf-8')
        for refs, message in (([bad], 'PNG, JPEG or WebP'), ([self.reference] * 9, 'at most 8')):
            args = argparse.Namespace(**dict(vars(self.args), project='storyboard', assignment_id='look-test-shot-02',
                                             fallback_worker=['gemini'], category='design', no_memory=True,
                                             image_ref=refs))
            with self.subTest(message=message), self.assertRaisesRegex(task_handoff.HandoffHeld, message):
                task_handoff._configuration(args, None)

    def test_assignment_contract_accepts_only_well_formed_image_identity(self):
        import assignment_receipts
        base = {'worker': 'codex', 'prompt_sha256': 'a' * 64, 'size': 'small', 'category': 'design',
                'claude_model': None, 'claude_effort': None, 'require_brief_check': True}
        good = {'references': [{'path': 'C:/refs/a.png', 'sha256': 'b' * 64}]}
        assignment_receipts._contract(dict(base, image=good))
        assignment_receipts._contract(dict(base, worker='gemini', image={'references': []}))
        for bad in (dict(base, worker='grok', image=good), dict(base, image=None),
                    dict(base, image={'references': [{'path': 'a.png'}]}),
                    dict(base, image={'references': good['references'] * 9}),
                    dict(base, image={'references': [], 'extra': 1})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                assignment_receipts._contract(bad)

    def test_no_image_fails_the_task(self):
        def no_image(command, stdin, work, env, **options):
            payload = {'result': 'I could not make it.', 'thread_id': THREAD}
            return subprocess.CompletedProcess(command, 0, json.dumps(payload), '')
        self.invoke.side_effect = no_image
        with patch.object(image_routes, 'proof_error', return_value=None):
            result = self.run_task()
        self.assertEqual(result['status'], 'failed')
        self.assertIn('without an image file', result['error'])

    def test_a_reference_changed_after_recording_is_held(self):
        real = image_routes.prepare

        def changed(*args, **kwargs):
            self.reference.write_bytes(PNG + b'changed')
            return real(*args, **kwargs)
        with patch.object(image_routes, 'proof_error', return_value=None), \
                patch.object(image_routes, 'prepare', side_effect=changed):
            result = self.run_task()
        self.assertEqual(result['status'], 'held')
        self.assertIn('changed', result['reason'])
        self.invoke.assert_not_called()

    def test_argument_rules(self):
        for changes, message in (({'worker': 'claude'}, 'only on codex or gemini'),
                                 ({'image_task': False}, '--image-ref needs --image-task'),
                                 ({'memory_query': 'faces'}, 'without memory recall'),
                                 ({'worktree_from': self.root}, 'scoped')):
            args = argparse.Namespace(**dict(vars(self.args), **changes))
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, message):
                dispatcher.dispatch(args, guard_factory=self.factory, store=self.store,
                                    workspaces=self.root / 'workspaces')
        self.invoke.assert_not_called()

    def test_a_reference_that_is_not_an_image_is_refused_before_any_record(self):
        self.reference.write_bytes(b'not an image at all')
        with patch.object(image_routes, 'proof_error', return_value=None), \
                self.assertRaisesRegex(ValueError, 'PNG, JPEG or WebP'):
            self.run_task()
        self.factory.assert_not_called()
        self.invoke.assert_not_called()
        self.assertEqual([path for path in self.store.root.glob('*') if path.is_dir()]
                         if self.store.root.exists() else [], [])

    def test_command_line_refuses_other_workers_and_fallbacks(self):
        base = ['--prompt-file', str(self.prompt), '--output', str(self.root / 'o.json'), '--task', 't',
                '--image-task']
        for argv in (['claude', *base], ['auto', *base], ['codex', *base, '--fallback-worker', 'claude']):
            with self.subTest(argv=argv[0]), self.assertRaises(SystemExit), \
                    patch('sys.stderr'):
                dispatcher.main(argv)

    def test_gemini_needs_its_model_listed_in_the_proof(self):
        proofs = self.root / 'proofs'
        proofs.mkdir()
        for worker, models in (('gemini', ['gemini-4-carbon-high']), ('codex', ['gpt-6-astra'])):
            (proofs / f'{worker}.json').write_text(json.dumps({
                'schema_version': 1, 'status': 'verified', 'worker': worker, 'models': models,
                'checks': {name: True for name in image_routes.REQUIRED_CHECKS},
                'fingerprints': {'module': 'current'}}), encoding='utf-8')
        with patch.object(image_routes, 'PROOFS', proofs), \
                patch.object(image_routes, 'fingerprints', return_value={'module': 'current'}):
            self.assertIsNone(image_routes.proof_error('gemini', 'gemini-4-carbon-high'))
            self.assertIn('no validation', image_routes.proof_error('gemini', 'gemini-4-neon-xhigh'))
            self.assertIn('no validation', image_routes.proof_error('gemini'))
            self.assertIsNone(image_routes.proof_error('codex', 'gpt-6-astra'))
            self.assertIn('no validation', image_routes.proof_error('codex', 'gpt-6-sol'))


if __name__ == '__main__':
    unittest.main()
