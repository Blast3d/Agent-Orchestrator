"""Validate local chat polling, terminal attribution, and stream bounds."""

from http.client import IncompleteRead
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from dispatch_worker import WorkerInterrupted, local_request
from ollama_chat_stream import OllamaStreamInterrupted, read_chat_stream


def stream(*events):
    return io.BytesIO(b''.join(json.dumps(event).encode('utf-8') + b'\n' for event in events))


class OllamaChatStreamTests(unittest.TestCase):
    def test_terminal_retains_answer_and_ollama_usage_only(self):
        response = stream(
            {'model': 'codex-chat-light', 'message': {'content': 'one', 'thinking': 'private'}, 'done': False},
            {'model': 'codex-chat-light', 'message': {'content': ' two'}, 'done': False},
            {'model': 'codex-chat-light', 'created_at': '2026-12-03T03:00:00Z',
             'message': {'content': ' three', 'tool_calls': [{'unused': True}]},
             'done': True, 'done_reason': 'stop', 'prompt_eval_count': 11, 'eval_count': 14,
             'eval_duration': 26},
        )
        self.assertEqual(read_chat_stream(response), {
            'model': 'codex-chat-light', 'created_at': '2026-12-03T03:00:00Z',
            'message': {'role': 'assistant', 'content': 'one two three'},
            'done': True, 'done_reason': 'stop', 'prompt_eval_count': 11, 'eval_count': 14,
            'eval_duration': 26,
        })

    def test_missing_terminal_cannot_publish_a_partial_reply(self):
        response = stream({'message': {'content': 'Partial'}, 'done': False})
        with self.assertRaisesRegex(OllamaStreamInterrupted, '^local_missing_terminal$'):
            read_chat_stream(response)

    def test_malformed_messages_report_no_raw_provider_payload(self):
        for response in (io.BytesIO(b'{"message":'), stream({'message': {'content': 5}})):
            with self.subTest(response=response), self.assertRaisesRegex(
                OllamaStreamInterrupted, '^local_invalid_stream$'
            ):
                read_chat_stream(response)

    def test_answer_bytes_and_wire_bytes_are_bounded(self):
        with patch('output_limits.TERMINAL_MAX', 4), self.assertRaisesRegex(
            OllamaStreamInterrupted, '^local_output_limit$'
        ):
            read_chat_stream(stream({'message': {'content': '\u00e9' * 3}, 'done': True}))
        with patch('output_limits.BUFFERED_STDOUT_MAX', 12), self.assertRaisesRegex(
            OllamaStreamInterrupted, '^local_output_limit$'
        ):
            read_chat_stream(io.BytesIO(b'\n' * 13))

    def test_local_dispatch_uses_the_inactivity_timeout_and_stream_reader(self):
        local = Mock()
        local.request.side_effect = lambda route, body, *, timeout, read_response: read_response(
            stream({'message': {'content': 'Reply'}, 'done': True})
        )
        with patch.dict(sys.modules, {'manage_local': local}):
            result = local_request('Brief', timeout_seconds=90)
        self.assertEqual(result['message']['content'], 'Reply')
        route, request_body = local.request.call_args.args
        self.assertEqual(route, 'chat')
        self.assertTrue(request_body['stream'])
        self.assertFalse(request_body['think'])
        self.assertEqual(local.request.call_args.kwargs['timeout'], 90)

    def test_incomplete_http_response_remains_uncertain(self):
        local = Mock()
        local.request.side_effect = IncompleteRead(b'partial data')
        with patch.dict(sys.modules, {'manage_local': local}), self.assertRaises(WorkerInterrupted) as caught:
            local_request('Brief')
        self.assertEqual(caught.exception.cause, 'local_transport_error')


if __name__ == '__main__':
    unittest.main()
