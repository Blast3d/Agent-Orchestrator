"""Assemble one bounded Ollama chat reply from its local NDJSON stream."""

import json

import output_limits

_COUNTERS = (
    'total_duration', 'load_duration', 'prompt_eval_count',
    'prompt_eval_duration', 'eval_count', 'eval_duration',
)


class OllamaStreamInterrupted(ValueError):
    """No confirmed terminal outcome was read from the local response."""


def read_chat_stream(response):
    """Return the provider's terminal metadata and assembled public answer."""
    answer, answer_bytes, wire_bytes = [], 0, 0
    while True:
        line = response.readline(output_limits.EVENT_MAX + 1)
        if not line:
            raise OllamaStreamInterrupted('local_missing_terminal')
        wire_bytes += len(line)
        if len(line) > output_limits.EVENT_MAX or wire_bytes > output_limits.BUFFERED_STDOUT_MAX:
            raise OllamaStreamInterrupted('local_output_limit')
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            raise OllamaStreamInterrupted('local_invalid_stream') from None
        if not isinstance(event, dict):
            raise OllamaStreamInterrupted('local_invalid_stream')
        if isinstance(event.get('error'), str) and event['error']:
            raise RuntimeError('Local Ollama reported a chat error.')
        message = event.get('message', {})
        if not isinstance(message, dict) or not isinstance(message.get('content', ''), str):
            raise OllamaStreamInterrupted('local_invalid_stream')
        content = message.get('content', '')
        try:
            answer_bytes += len(content.encode('utf-8'))
        except UnicodeEncodeError:
            raise OllamaStreamInterrupted('local_invalid_stream') from None
        if answer_bytes > output_limits.TERMINAL_MAX:
            raise OllamaStreamInterrupted('local_output_limit')
        if content:
            answer.append(content)
        if event.get('done') is True:
            break
    # The last event describes the whole turn. Retain only the public answer
    # and Ollama's terminal model, stop reason, and usage metadata.
    result = {'done': True, 'message': {'role': 'assistant', 'content': ''.join(answer)}}
    for key in ('model', 'created_at', 'done_reason'):
        value = event.get(key)
        if isinstance(value, str) and len(value) <= 256 and value.isascii() and value.isprintable():
            result[key] = value
    for key in _COUNTERS:
        value = event.get(key)
        if type(value) is int and value >= 0:
            result[key] = value
    return result
