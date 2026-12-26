import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_brain_dashboard as base


class SkillDashboardTests(unittest.TestCase):
    setUp = base.DashboardTests.setUp
    stop = base.DashboardTests.stop
    request = base.DashboardTests.request

    def test_skill_shortcuts_allow_only_known_pack_queries(self):
        for query in ('', '?pack=video', '?pack=modeling', '?pack=engineering'):
            status, headers, body = self.request(path='/skills' + query)
            self.assertEqual(status, 200, query)
            self.assertIn('id=\'pack-choices\'', body)
            self.assertIn('nonce-' + self.server.nonce, headers['Content-Security-Policy'])
        for query in ('?pack=other', '?pack=video&pack=engineering', '?run=1', '?pack=video&execute=yes'):
            self.assertIn(self.request(path='/skills' + query)[0], (400, 404))

    def test_projects_and_preview_are_local_and_review_binds_the_exact_selection(self):
        config = self.root / 'config'
        config.mkdir(exist_ok=True)
        skills = self.root / 'skills'
        skills.mkdir()
        refs = []
        for skill in ('debug', 'verify'):
            path = skills / skill / 'SKILL.md'
            path.parent.mkdir()
            path.write_text(f'---\nname: {skill}\ndescription: {skill} test\n---\nRead {skill} evidence.', encoding='utf-8')
            refs.append({'id': skill, 'root': 'test', 'path': skill + '/SKILL.md'})
        manifest = {'schema_version': 1, 'roots': {'test': '${orchestrator}/skills'},
                    'packs': [{'id': 'core', 'label': 'Core', 'description': 'Test', 'skills': refs}],
                    'projects': {'openwhispr': ['core'], 'other': ['core']}}
        (config / 'skill-packs.json').write_text(json.dumps(manifest), encoding='utf-8')
        self.assertEqual(self.request(path='/api/skills/projects', authorized=False)[0], 403)
        self.assertEqual(self.request(path='/api/skills/projects')[2], {'projects': ['openwhispr', 'other']})
        self.assertEqual(self.request(path='/api/skills/projects?project_id=alpha')[0], 400)
        data = {'project_id': 'openwhispr', 'task': 'Diagnose a test'}
        with patch('skill_flow.evaluate') as provider, patch('skill_flow.Thread') as worker, \
                patch('skill_catalog.Path.home', return_value=self.root):
            slots = self.server.jev_slots
            with slots, slots:
                self.assertEqual(self.request('POST', '/api/skills/recommend', data=dict(data, jev=True))[0], 503)
                status, _, plan = self.request('POST', '/api/skills/recommend', data=data)
                self.assertEqual(status, 200, plan)
            selection = {'project_id': 'openwhispr', 'plan_id': plan['id'], 'skill_ids': ['debug'],
                         'expected_manifest_sha256': plan['manifest_sha256']}
            self.assertEqual(self.request('POST', '/api/skills/preview', data=selection, origin=False)[0], 403)
            self.assertEqual(self.request('POST', '/api/skills/preview', data=dict(selection, project_id='other'))[0], 400)
            status, _, preview = self.request('POST', '/api/skills/preview', data=selection)
            self.assertEqual(status, 200, preview)
            self.assertIn('Read debug evidence.', preview['text'])
            self.assertNotIn('Read verify evidence.', preview['text'])
            saved = self.request(path='/api/skills/plan?project_id=openwhispr&plan_id=' + plan['id'])[2]
            self.assertEqual(saved, plan)
            review = dict(selection, reviewer='Lead', note='I verified the selected debugging instructions.')
            self.assertEqual(self.request('POST', '/api/skills/review', data=review)[0], 400)
            review['expected_context_sha256'] = preview['sha256']
            self.assertEqual(self.request('POST', '/api/skills/review', data=dict(review, skill_ids=['verify']))[0], 400)
            status, _, reviewed = self.request('POST', '/api/skills/review', data=review)
            self.assertEqual(status, 200, reviewed)
            self.assertEqual(reviewed['context'], preview)
            changed = dict(selection, skill_ids=['verify'])
            other = self.request('POST', '/api/skills/preview', data=changed)[2]
            changed_review = dict(review, skill_ids=['verify'], expected_context_sha256=other['sha256'])
            self.assertEqual(self.request('POST', '/api/skills/review', data=changed_review)[0], 400)
            execute = {'project_id': 'openwhispr', 'plan_id': plan['id'], 'worker': 'codex'}
            self.assertEqual(self.request('POST', '/api/skills/execute', data=execute)[0], 400)
            execute['expected_context_sha256'] = other['sha256']
            self.assertEqual(self.request('POST', '/api/skills/execute', data=execute)[0], 400)
            execute['expected_context_sha256'] = preview['sha256']
            (skills / 'debug/SKILL.md').write_text('---\ndescription: Changed\n---\nChanged.', encoding='utf-8')
            self.assertEqual(self.request('POST', '/api/skills/execute', data=execute)[0], 400)
        provider.assert_not_called()
        worker.assert_not_called()

    def test_catalog_requires_token_and_passes_exact_project(self):
        with patch('skill_flow.catalog', return_value={'project_id': 'openwhispr', 'packs': []}) as call:
            self.assertEqual(self.request(path='/api/skills/catalog?project_id=openwhispr', authorized=False)[0], 403)
            status, _, value = self.request(path='/api/skills/catalog?project_id=openwhispr')
        self.assertEqual(status, 200, value)
        call.assert_called_once_with(self.root, 'openwhispr')

    def test_recommend_rejects_cross_origin_and_unknown_fields(self):
        data = {'project_id': 'openwhispr', 'task': 'Fix a test', 'jev': False}
        with patch('skill_flow.recommend', return_value={'id': 'a' * 32}) as call:
            self.assertEqual(self.request('POST', '/api/skills/recommend', data=data, origin=False)[0], 403)
            self.assertEqual(self.request('POST', '/api/skills/recommend', data=dict(data, path='secret'))[0], 400)
            status, _, value = self.request('POST', '/api/skills/recommend', data=data)
        self.assertEqual(status, 200, value)
        call.assert_called_once_with(self.root, 'openwhispr', 'Fix a test', jev=False, run_id=None)
