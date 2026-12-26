import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'app'), str(ROOT / 'scripts')]
from portable_setup import initialize
from package_app import extract_checked, source_files


class PackagingTests(unittest.TestCase):
    def test_bootstrap_preserves_existing_even_incomplete_data(self):
        with tempfile.TemporaryDirectory(prefix='package with spaces ') as folder:
            root = Path(folder)
            initialize(root, home=root / 'new user')
            files = ['config/workers.json', 'config/ollama-profile.json', 'runtime/policy.json']
            for name in files:
                (root / name).write_bytes(b'private custom settings\x00')
            result = initialize(root, home=root / 'different user')
            self.assertEqual(result['created'], [])
            for name in files:
                self.assertEqual((root / name).read_bytes(), b'private custom settings\x00')

    def test_configuration_uses_target_install_and_user(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            initialize(root, home=root / 'user')
            data = json.loads((root / 'config/workers.json').read_text())
            self.assertEqual(data['application_root'], str(root.resolve()))
            self.assertFalse(data['policy']['automatic_billable_fallback'])
            self.assertIn(str(root / 'user'), data['workers'][0]['executable'])

    def test_fresh_install_hands_off_to_opus_5_5(self):
        from unittest.mock import patch
        import claude_models
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            initialize(root, home=root / 'user')
            with patch.object(claude_models, 'ROOT', root):
                self.assertEqual(claude_models.select_model('coordinator'), 'claude-opus-5-5')

    def test_source_selection_excludes_private_state_and_copies(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            included = ['app/module.py', 'docs/guide.md', 'orchestrator.py', '.gitignore',
                        'Open Orchestrator Viewer.cmd', 'config/skill-packs.json',
                        '.agents/skills/relay-request-triage/SKILL.md']
            excluded = ['runtime/policy.json', 'runs/task/prompt.md', '.orchestration/secret.md',
                        'config/workers.json', '.claude/settings.local.json', 'app/.env',
                        'config/private.json', '.agents/mcp_config.json',
                        '.agents/skills/private/SKILL.md', '.agents/skills/relay-request-triage/notes.md',
                        'app/credentials.json', 'app/secrets.json', 'app/private.sqlite',
                        'app/__pycache__/cache.pyc', 'archive/old.py', 'Open Panel Results.cmd']
            for relative in included + excluded:
                file = root / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text('fixture')
            self.assertEqual({str(p).replace('\\', '/') for p in source_files(root)}, set(included))

    def test_source_selection_rejects_incomplete_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaisesRegex(ValueError, 'skill-packs.json'):
                source_files(root)
            (root / 'config').mkdir()
            (root / 'config/skill-packs.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'relay-request-triage'):
                source_files(root)

    def test_packaged_catalog_loads_local_instructions_without_editor_profiles(self):
        from unittest.mock import patch
        from skill_catalog import catalog, load_selected

        with tempfile.TemporaryDirectory(prefix='package skills ') as folder:
            root = Path(folder)
            home = root / 'empty profile'
            home.mkdir()
            for relative in source_files(ROOT):
                if relative.parts[0] in ('config', '.agents'):
                    (root / relative).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / relative, root / relative)
            with patch.object(Path, 'home', return_value=home):
                result = catalog(root, 'agent-orchestrator')
                installed = {s['id']: s['sha256'] for p in result['packs'] for s in p['skills']}
                self.assertEqual(set(installed), {'orchestrator-relay-triage'})
                packet = load_selected(root, 'agent-orchestrator', list(installed),
                                       result['manifest_sha256'], installed)
                self.assertIn('# Relay request triage', packet['text'])
                other = catalog(root, 'openwhispr')
                self.assertFalse(any(p['skills'] for p in other['packs']))

    def test_archive_traversal_is_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / 'bad.zip'
            with zipfile.ZipFile(archive, 'w') as stream:
                stream.writestr('../escape.txt', 'bad')
            with self.assertRaises(ValueError):
                extract_checked(archive, root / 'extracted')
            self.assertFalse((root / 'escape.txt').exists())


if __name__ == '__main__':
    unittest.main()
