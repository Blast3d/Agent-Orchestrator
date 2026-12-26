import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

import antigravity_image_tools as gate

MAIN_ID = '2ea3f74d-8c20-4a9c-a84a-c50e93604860'
SUBAGENT_ID = '0b5af063-dae2-430b-9152-4ad3f9574f06'
OTHER_ID = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'


class _FakeReparseStat:
    def __init__(self, real_stat, reparse_flag):
        self._real = real_stat
        self.st_mode = real_stat.st_mode
        self.st_file_attributes = getattr(real_stat, 'st_file_attributes', 0) | reparse_flag

    def __getattr__(self, name):
        return getattr(self._real, name)


class TestAntigravityImageTools(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

        self.refs_dir = self.root / 'refs'
        self.refs_dir.mkdir()
        self.ref_image = self.refs_dir / 'reference.png'
        self.ref_image.write_bytes(b'\x89PNG\r\n\x1a\n')

        self.outside_image = self.root / 'x.png'
        self.outside_image.write_bytes(b'outside')

        self.sibling_dir = self.root / 'refs_sibling'
        self.sibling_dir.mkdir()
        self.sibling_image = self.sibling_dir / 'sibling.png'
        self.sibling_image.write_bytes(b'sibling')

        self.registry_file = self.root / 'registry.txt'
        self.log_file = self.root / 'antigravity-image.ndjson'

        log_patcher = mock.patch.object(gate, 'LOG_PATH', self.log_file)
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

    def _payload(self, name, args, conversation_id=MAIN_ID):
        body = {'toolCall': {'name': name, 'args': args}}
        if conversation_id is not None:
            body['conversationId'] = conversation_id
        return body

    def _run_main(self, stdin_text, argv=None):
        if argv is None:
            argv = ['antigravity_image_tools.py', str(self.refs_dir), str(self.registry_file)]
        stdout = io.StringIO()
        with mock.patch.object(sys, 'stdin', io.StringIO(stdin_text)), \
                mock.patch.object(sys, 'stdout', stdout), \
                mock.patch.object(sys, 'argv', argv):
            gate.main()
        lines = stdout.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        reply = json.loads(lines[0])
        self.assertIn(reply.get('decision'), ('allow', 'deny'))
        self.assertIsInstance(reply.get('reason'), str)
        self.assertTrue(reply['reason'])
        return reply

    def test_probe_sequence_allowed_and_schedule_denied(self):
        invoke_payload = {
            'artifactDirectoryPath': str(self.root / 'brain' / MAIN_ID),
            'conversationId': MAIN_ID,
            'lastUserInput': 'Create a gray square image',
            'modelName': 'gemini-4-carbon-high',
            'stepIdx': 2,
            'transcriptPath': str(self.root / 'transcript_full.jsonl'),
            'workspacePaths': [str(self.root)],
            'toolCall': {
                'name': 'invoke_subagent',
                'args': {
                    'Prompt': 'Generate exactly ONE image matching the reference.',
                    'Role': 'Image Generator',
                    'TypeName': 'image-generator',
                },
            },
        }
        allowed, _, _ = gate.decide(invoke_payload, self.refs_dir, self.registry_file)
        self.assertTrue(allowed)

        gen_payload = self._payload(
            'generate_image',
            {
                'AspectRatio': '1:1',
                'ImageName': 'gray_square_centered',
                'ImagePaths': [self.ref_image.as_posix()],
                'Prompt': 'A plain flat mid-gray square centered on white.',
            },
            conversation_id=SUBAGENT_ID,
        )
        allowed, _, _ = gate.decide(gen_payload, self.refs_dir, self.registry_file)
        self.assertTrue(allowed)

        sub_to_main = self._payload(
            'send_message',
            {
                'Message': 'C:\\out\\gray_square_centered_1796705783769.jpg',
                'Recipient': MAIN_ID,
            },
            conversation_id=SUBAGENT_ID,
        )
        allowed, _, _ = gate.decide(sub_to_main, self.refs_dir, self.registry_file)
        self.assertTrue(allowed)

        main_to_sub = self._payload(
            'send_message',
            {
                'Message': 'Please retry with higher contrast.',
                'Recipient': SUBAGENT_ID,
            },
            conversation_id=MAIN_ID,
        )
        allowed, _, _ = gate.decide(main_to_sub, self.refs_dir, self.registry_file)
        self.assertTrue(allowed)

        schedule_payload = self._payload(
            'schedule',
            {'DurationSeconds': 25, 'Prompt': 'Retry later'},
            conversation_id=MAIN_ID,
        )
        allowed, _, _ = gate.decide(schedule_payload, self.refs_dir, self.registry_file)
        self.assertFalse(allowed)

        registered = self.registry_file.read_text(encoding='utf-8').splitlines()
        self.assertEqual(registered, [MAIN_ID, SUBAGENT_ID])

    def test_metadata_keys_accepted_on_allowed_tools_without_inspection(self):
        self.registry_file.write_text(f'{MAIN_ID}\n{SUBAGENT_ID}\n', encoding='utf-8')
        cases = [
            self._payload(
                'invoke_subagent',
                {
                    'TypeName': 'image-generator',
                    'Prompt': 'Draw a circle',
                    'toolAction': 'delegating',
                    'toolSummary': {'opaque': [1, 2, 3]},
                },
                MAIN_ID,
            ),
            self._payload(
                'generate_image',
                {
                    'Prompt': 'Draw a circle',
                    'toolAction': None,
                    'toolSummary': 'Generate image',
                },
                SUBAGENT_ID,
            ),
            self._payload(
                'send_message',
                {
                    'Recipient': MAIN_ID,
                    'Message': 'Done',
                    'toolAction': 123,
                    'toolSummary': 'Reply to main',
                },
                SUBAGENT_ID,
            ),
        ]
        for payload in cases:
            allowed, _, _ = gate.decide(payload, self.refs_dir, self.registry_file)
            self.assertTrue(allowed)

        denied_payload = self._payload(
            'read_file',
            {'Path': str(self.ref_image), 'toolAction': 'read', 'toolSummary': 'Read file'},
            MAIN_ID,
        )
        allowed, _, _ = gate.decide(denied_payload, self.refs_dir, self.registry_file)
        self.assertFalse(allowed)

    def test_registry_append_only_and_ignores_non_uuid(self):
        self.registry_file.write_text(MAIN_ID, encoding='utf-8')
        allowed, _, _ = gate.decide(
            self._payload('generate_image', {'Prompt': 'Blue square'}, conversation_id=SUBAGENT_ID),
            self.refs_dir,
            self.registry_file,
        )
        self.assertTrue(allowed)
        self.assertEqual(
            self.registry_file.read_text(encoding='utf-8').splitlines(),
            [MAIN_ID, SUBAGENT_ID],
        )

        for bad_id in ('not-a-uuid', MAIN_ID.upper(), f'{OTHER_ID}\n', 12345):
            gate.decide(
                self._payload('generate_image', {'Prompt': 'Red square'}, conversation_id=bad_id),
                self.refs_dir,
                self.registry_file,
            )
        self.assertEqual(
            self.registry_file.read_text(encoding='utf-8').splitlines(),
            [MAIN_ID, SUBAGENT_ID],
        )

    def test_invoke_subagent_validation(self):
        for bad_type in ('research-google', 'browser', 'self', '', 123, None):
            payload = self._payload(
                'invoke_subagent',
                {'TypeName': bad_type, 'Prompt': 'Draw a star'},
            )
            allowed, _, _ = gate.decide(payload, self.refs_dir, self.registry_file)
            self.assertFalse(allowed, f'expected deny for TypeName={bad_type!r}')

        bad_args_cases = [
            {'TypeName': 'image-generator', 'Prompt': ''},
            {'TypeName': 'image-generator', 'Prompt': '   \n\t  '},
            {'TypeName': 'image-generator', 'Prompt': 'a' * 20001},
            {'TypeName': 'image-generator', 'Prompt': 42},
            {'TypeName': 'image-generator', 'Prompt': 'Draw', 'Role': 'r' * 201},
            {'TypeName': 'image-generator', 'Prompt': 'Draw', 'Role': None},
            {'TypeName': 'image-generator', 'Prompt': 'Draw', 'Model': 'pro'},
            {'TypeName': 'image-generator'},
            {'Prompt': 'Draw'},
        ]
        for args in bad_args_cases:
            allowed, _, _ = gate.decide(
                self._payload('invoke_subagent', args),
                self.refs_dir,
                self.registry_file,
            )
            self.assertFalse(allowed, f'expected deny for args={args!r}')

        good_args_cases = [
            {'TypeName': 'image-generator', 'Prompt': 'Draw a triangle'},
            {'TypeName': 'image-generator', 'Prompt': 'p' * 20000, 'Role': ''},
            {'TypeName': 'image-generator', 'Prompt': 'Draw', 'Role': 'r' * 200},
        ]
        for args in good_args_cases:
            allowed, _, _ = gate.decide(
                self._payload('invoke_subagent', args),
                self.refs_dir,
                self.registry_file,
            )
            self.assertTrue(allowed, f'expected allow for args={args!r}')

    def test_generate_image_path_rules(self):
        # Allowed without ImagePaths or with an empty list
        for args in ({'Prompt': 'A flat square'}, {'Prompt': 'A flat square', 'ImagePaths': []}):
            allowed, _, _ = gate.decide(
                self._payload('generate_image', args, SUBAGENT_ID),
                self.refs_dir,
                self.registry_file,
            )
            self.assertTrue(allowed)

        # Allowed suffixes, nested folder, uppercase extension, and up to 8 paths
        nested = self.refs_dir / 'sub'
        nested.mkdir()
        valid_files = [
            self.ref_image,
            self.refs_dir / 'photo.jpg',
            self.refs_dir / 'photo.jpeg',
            self.refs_dir / 'graphic.webp',
            self.refs_dir / 'UPPER.PNG',
            nested / 'nested.JPG',
            nested / 'extra1.png',
            nested / 'extra2.webp',
        ]
        for path in valid_files[1:]:
            path.write_bytes(b'img')

        allowed, _, _ = gate.decide(
            self._payload(
                'generate_image',
                {'Prompt': 'Combine refs', 'ImagePaths': [str(p) for p in valid_files]},
                SUBAGENT_ID,
            ),
            self.refs_dir,
            self.registry_file,
        )
        self.assertTrue(allowed)

        # More than 8 paths denied
        ninth = nested / 'extra3.png'
        ninth.write_bytes(b'img')
        allowed, _, _ = gate.decide(
            self._payload(
                'generate_image',
                {'Prompt': 'Too many refs', 'ImagePaths': [str(p) for p in valid_files + [ninth]]},
                SUBAGENT_ID,
            ),
            self.refs_dir,
            self.registry_file,
        )
        self.assertFalse(allowed)

        # Disallowed file types and bad paths
        txt_file = self.refs_dir / 'notes.txt'
        txt_file.write_text('not an image', encoding='utf-8')
        dir_with_png_suffix = self.refs_dir / 'folder.png'
        dir_with_png_suffix.mkdir()

        bad_paths = [
            str(self.sibling_image),
            str(self.outside_image),
            f'{self.refs_dir.as_posix()}/../x.png',
            'reference.png',
            'refs/reference.png',
            str(self.refs_dir / 'missing.png'),
            str(txt_file),
            str(dir_with_png_suffix),
            str(self.refs_dir),
            f'{self.ref_image.as_posix()}/',
            r'\\server\share\reference.png',
            '//server/share/reference.png',
            r'\\?\C:\jobs\j1\work\refs\reference.png',
            r'\\.\C:\jobs\j1\work\refs\reference.png',
            f'{self.ref_image}\x00.png',
        ]
        if os.name == 'nt':
            bad_paths.extend(['C:reference.png', '/refs/reference.png'])

        for bad_path in bad_paths:
            allowed, _, _ = gate.decide(
                self._payload(
                    'generate_image',
                    {'Prompt': 'Use bad ref', 'ImagePaths': [bad_path]},
                    SUBAGENT_ID,
                ),
                self.refs_dir,
                self.registry_file,
            )
            self.assertFalse(allowed, f'expected deny for ImagePaths entry {bad_path!r}')

        # Wrong ImagePaths container or entry type
        for bad_image_paths in (str(self.ref_image), None, [123], [str(self.ref_image), None]):
            allowed, _, _ = gate.decide(
                self._payload(
                    'generate_image',
                    {'Prompt': 'Bad type', 'ImagePaths': bad_image_paths},
                    SUBAGENT_ID,
                ),
                self.refs_dir,
                self.registry_file,
            )
            self.assertFalse(allowed)

        # Nonexistent refs_dir denied when ImagePaths is non-empty
        allowed, _, _ = gate.decide(
            self._payload(
                'generate_image',
                {'Prompt': 'Missing refs dir', 'ImagePaths': [str(self.ref_image)]},
                SUBAGENT_ID,
            ),
            self.root / 'no_such_refs',
            self.registry_file,
        )
        self.assertFalse(allowed)

    def test_generate_image_rejects_symlinks(self):
        real_sub = self.refs_dir / 'real_sub'
        real_sub.mkdir()
        inner_img = real_sub / 'inner.png'
        inner_img.write_bytes(b'img')

        sym_outside_file = self.refs_dir / 'link_out.png'
        sym_inside_file = self.refs_dir / 'link_in.png'
        sym_inside_dir = self.refs_dir / 'link_dir_in'
        sym_outside_dir = self.refs_dir / 'link_dir_out'
        try:
            os.symlink(self.outside_image, sym_outside_file)
            os.symlink(self.ref_image, sym_inside_file)
            os.symlink(real_sub, sym_inside_dir, target_is_directory=True)
            os.symlink(self.sibling_dir, sym_outside_dir, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f'symlinks are not available in this environment: {exc}')

        for path in (
            sym_outside_file,
            sym_inside_file,
            sym_inside_dir / 'inner.png',
            sym_outside_dir / 'sibling.png',
        ):
            allowed, _, _ = gate.decide(
                self._payload(
                    'generate_image',
                    {'Prompt': 'Symlink ref', 'ImagePaths': [str(path)]},
                    SUBAGENT_ID,
                ),
                self.refs_dir,
                self.registry_file,
            )
            self.assertFalse(allowed, f'expected deny for symlink path {path!r}')

    def test_generate_image_rejects_windows_reparse_points(self):
        nested = self.refs_dir / 'nested'
        nested.mkdir()
        inside = nested / 'inside.png'
        inside.write_bytes(b'img')
        payload = self._payload(
            'generate_image',
            {'Prompt': 'Nested ref', 'ImagePaths': [str(inside)]},
            SUBAGENT_ID,
        )
        allowed, _, _ = gate.decide(payload, self.refs_dir, self.registry_file)
        self.assertTrue(allowed)

        reparse_flag = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x0400)
        real_lstat = os.lstat

        for flagged_path in (inside, nested):
            flagged_norms = {
                os.path.normcase(os.path.normpath(os.fspath(flagged_path))),
                os.path.normcase(os.path.normpath(os.fspath(flagged_path.resolve(strict=True)))),
            }

            def fake_lstat(path, *args, _norms=flagged_norms, **kwargs):
                st = real_lstat(path, *args, **kwargs)
                try:
                    norm = os.path.normcase(os.path.normpath(os.fspath(path)))
                except TypeError:
                    return st
                if norm in _norms:
                    return _FakeReparseStat(st, reparse_flag)
                return st

            with mock.patch.object(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', reparse_flag, create=True), \
                    mock.patch.object(os, 'lstat', new=fake_lstat):
                allowed, _, _ = gate.decide(payload, self.refs_dir, self.registry_file)
                self.assertFalse(allowed, f'expected deny when {flagged_path} is a reparse point')

        self.assertTrue(
            gate._stat_is_symlink_or_reparse(types.SimpleNamespace(st_mode=stat.S_IFLNK | 0o777))
        )
        self.assertFalse(
            gate._stat_is_symlink_or_reparse(
                types.SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0)
            )
        )

    def test_generate_image_args_validation(self):
        bad_cases = [
            {'Prompt': 'Draw', 'OutputPath': str(self.outside_image)},
            {'Prompt': 'Draw', 'ImageName': '../x'},
            {'Prompt': 'Draw', 'ImageName': '-leading'},
            {'Prompt': 'Draw', 'ImageName': '_leading'},
            {'Prompt': 'Draw', 'ImageName': ''},
            {'Prompt': 'Draw', 'ImageName': 'a' * 65},
            {'Prompt': 'Draw', 'ImageName': 'good_name\n'},
            {'Prompt': 'Draw', 'ImageName': 123},
            {'Prompt': 'Draw', 'AspectRatio': '7:3'},
            {'Prompt': 'Draw', 'AspectRatio': ''},
            {'Prompt': 'Draw', 'AspectRatio': None},
            {'Prompt': ''},
            {'Prompt': '   '},
            {'Prompt': 'p' * 20001},
            {'Prompt': None},
        ]
        for args in bad_cases:
            allowed, _, _ = gate.decide(
                self._payload('generate_image', args, SUBAGENT_ID),
                self.refs_dir,
                self.registry_file,
            )
            self.assertFalse(allowed, f'expected deny for args={args!r}')

        for ratio in ('1:1', '2:3', '3:2', '3:4', '4:3', '4:5', '5:4', '9:16', '16:9', '21:9'):
            allowed, _, _ = gate.decide(
                self._payload(
                    'generate_image',
                    {'Prompt': 'Draw', 'AspectRatio': ratio, 'ImageName': 'A1_b-2'},
                    SUBAGENT_ID,
                ),
                self.refs_dir,
                self.registry_file,
            )
            self.assertTrue(allowed, f'expected allow for AspectRatio={ratio!r}')

        for name in ('a', 'A_1-b', 'x' * 64):
            allowed, _, _ = gate.decide(
                self._payload('generate_image', {'Prompt': 'p' * 20000, 'ImageName': name}, SUBAGENT_ID),
                self.refs_dir,
                self.registry_file,
            )
            self.assertTrue(allowed, f'expected allow for ImageName={name!r}')

    def test_send_message_validation(self):
        self.registry_file.write_text(f'{MAIN_ID}\n{SUBAGENT_ID}\n', encoding='utf-8')

        denied_cases = [
            (MAIN_ID, {'Recipient': OTHER_ID, 'Message': 'unregistered'}),
            (MAIN_ID, {'Recipient': MAIN_ID, 'Message': 'self message'}),
            (MAIN_ID, {'Recipient': 'not-a-uuid', 'Message': 'bad recipient'}),
            (MAIN_ID, {'Recipient': SUBAGENT_ID.upper(), 'Message': 'uppercase uuid'}),
            (MAIN_ID, {'Recipient': f'{SUBAGENT_ID}\n', 'Message': 'trailing newline'}),
            (MAIN_ID, {'Recipient': None, 'Message': 'none recipient'}),
            (None, {'Recipient': SUBAGENT_ID, 'Message': 'missing caller conversationId'}),
            (MAIN_ID, {'Recipient': SUBAGENT_ID, 'Message': 'm' * 20001}),
            (MAIN_ID, {'Recipient': SUBAGENT_ID, 'Message': 99}),
            (MAIN_ID, {'Recipient': SUBAGENT_ID, 'Message': 'ok', 'Subject': 'extra'}),
        ]
        for caller_id, args in denied_cases:
            allowed, _, _ = gate.decide(
                self._payload('send_message', args, conversation_id=caller_id),
                self.refs_dir,
                self.registry_file,
            )
            self.assertFalse(allowed, f'expected deny for caller={caller_id!r}, args={args!r}')

        for msg in ('', 'm' * 20000):
            allowed, _, _ = gate.decide(
                self._payload('send_message', {'Recipient': SUBAGENT_ID, 'Message': msg}, MAIN_ID),
                self.refs_dir,
                self.registry_file,
            )
            self.assertTrue(allowed)

    def test_main_malformed_stdin_and_bad_argv_fail_closed(self):
        malformed_inputs = [
            '{not valid json',
            '',
            '[]',
            json.dumps({'conversationId': MAIN_ID}),
            json.dumps({
                'conversationId': MAIN_ID,
                'toolCall': {
                    'name': 'generate_image',
                    'args': {'Prompt': 'one'},
                    'arguments': {'Prompt': 'two'},
                },
            }),
        ]
        for raw_stdin in malformed_inputs:
            reply = self._run_main(raw_stdin)
            self.assertEqual(reply['decision'], 'deny', f'expected deny for stdin={raw_stdin!r}')

        reply = self._run_main(
            json.dumps(self._payload('generate_image', {'Prompt': 'Draw'})),
            argv=['antigravity_image_tools.py'],
        )
        self.assertEqual(reply['decision'], 'deny')

    def test_logs_and_details_never_contain_prompts_or_paths(self):
        secret_prompt = 'SECRET_PROMPT_CANARY_9911'
        secret_message = 'SECRET_MESSAGE_CANARY_8822'
        secret_role = 'SECRET_ROLE_CANARY_7733'
        secret_img_name = 'secret_img_6644'
        secret_action = 'SECRET_ACTION_CANARY_5555'
        secret_summary = 'SECRET_SUMMARY_CANARY_4466'

        payloads = [
            self._payload(
                'invoke_subagent',
                {
                    'TypeName': 'image-generator',
                    'Prompt': secret_prompt,
                    'Role': secret_role,
                    'toolAction': secret_action,
                    'toolSummary': secret_summary,
                },
                MAIN_ID,
            ),
            self._payload(
                'generate_image',
                {
                    'Prompt': secret_prompt,
                    'ImagePaths': [self.ref_image.as_posix()],
                    'ImageName': secret_img_name,
                    'AspectRatio': '1:1',
                    'toolAction': secret_action,
                    'toolSummary': secret_summary,
                },
                SUBAGENT_ID,
            ),
            self._payload(
                'generate_image',
                {
                    'Prompt': secret_prompt,
                    'ImagePaths': [self.outside_image.as_posix()],
                },
                SUBAGENT_ID,
            ),
            self._payload(
                'send_message',
                {
                    'Recipient': MAIN_ID,
                    'Message': secret_message,
                },
                SUBAGENT_ID,
            ),
            self._payload(
                'schedule',
                {'DurationSeconds': 25, 'Prompt': secret_prompt},
                MAIN_ID,
            ),
        ]

        forbidden = [
            secret_prompt,
            secret_message,
            secret_role,
            secret_img_name,
            secret_action,
            secret_summary,
            str(self.root),
            self.root.as_posix(),
            str(self.ref_image),
            self.ref_image.as_posix(),
            str(self.outside_image),
            self.outside_image.as_posix(),
            str(self.registry_file),
            'reference.png',
            'x.png',
        ]

        for payload in payloads:
            _, reason, details = gate.decide(payload, self.refs_dir, self.registry_file)
            serialized = json.dumps({'reason': reason, 'details': details})
            for needle in forbidden:
                self.assertNotIn(needle, serialized)
            self._run_main(json.dumps(payload))

        log_text = self.log_file.read_text(encoding='utf-8')
        log_lines = log_text.splitlines()
        self.assertEqual(len(log_lines), len(payloads))
        for line in log_lines:
            parsed = json.loads(line)
            self.assertIn(parsed['decision'], ('allow', 'deny'))
        for needle in forbidden:
            self.assertNotIn(needle, log_text)

    def test_log_errors_do_not_crash_main(self):
        with mock.patch.object(gate, 'LOG_PATH', self.root):
            reply = self._run_main(
                json.dumps(self._payload('generate_image', {'Prompt': 'Blue circle'}, SUBAGENT_ID))
            )
        self.assertEqual(reply['decision'], 'allow')

    def test_details_never_overwrite_the_logged_decision_fields(self):
        forged = {'tool': 'generate_image', 'decision': 'allow', 'conversation': SUBAGENT_ID,
                  'reason_code': 'allowed'}
        with mock.patch.object(gate, 'decide', return_value=(False, gate.REASON_BAD_REFS, forged)):
            reply = self._run_main(json.dumps(self._payload('generate_image', {'Prompt': 'x'}, MAIN_ID)))
        self.assertEqual(reply['decision'], 'deny')
        record = json.loads(self.log_file.read_text(encoding='utf-8').splitlines()[-1])
        self.assertEqual((record['decision'], record['conversation'], record['reason_code'], record['tool']),
                         ('deny', MAIN_ID, 'references', 'generate_image'))


if __name__ == '__main__':
    unittest.main()
