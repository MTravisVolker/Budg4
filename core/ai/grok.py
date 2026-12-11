import json
import urllib.error
import urllib.request
from datetime import date

from core.ai.tools import TOOLS, run_tool


GROK_MODEL = 'grok-4.7'
GROK_URL = 'https://api.x.ai/v1/responses'
MAX_TOOL_ROUNDS = 6


class GrokError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def _scrub(text, api_key):
    cleaned = str(text or '')
    if api_key:
        cleaned = cleaned.replace(api_key, '')
    return cleaned.strip()[:400]


def post_responses(api_key, payload, timeout=120):
    request = urllib.request.Request(
        GROK_URL,
        data=json.dumps(payload).encode(),
        headers={
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
        },
        method='POST',
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = _scrub(exc.read().decode(errors='replace'), api_key)
        if exc.code in (401, 403):
            raise GrokError('Grok rejected that API key.', status=400)
        if exc.code == 429:
            raise GrokError('Grok is rate limiting requests. Wait a moment and try again.', status=429)
        raise GrokError(detail or 'Grok could not answer just now.', status=502)
    except urllib.error.URLError:
        raise GrokError('Could not reach Grok.', status=502)
    except TimeoutError:
        raise GrokError('Grok took too long to answer.', status=504)


def _output_parts(payload):
    texts = []
    calls = []
    for item in payload.get('output') or []:
        kind = item.get('type')
        if kind == 'function_call':
            calls.append(item)
            continue
        if kind != 'message':
            continue
        content = item.get('content')
        if isinstance(content, str):
            texts.append(content)
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, str):
                    texts.append(block)
                elif isinstance(block, dict):
                    texts.append(block.get('text') or '')
    return '\n'.join(part for part in texts if part).strip(), calls


def _call_arguments(item):
    raw = item.get('arguments')
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def answer_with_grok(user, api_key, messages, today=None):
    today = today or date.today()
    instructions = (
        'You are the assistant inside Budg, a personal budget app. '
        f'Today is {today.isoformat()}. '
        'Answer questions about this user from the tools. '
        'A bill or account balance is listed on its pay date, or on its due date when the pay date is empty. '
        'For bills missing from a month, call bills_missing_from_period before you answer. '
        'Never invent bills, accounts, amounts, or dates. '
        'If the tools do not contain the answer, say what you looked for and that you could not find it. '
        'Keep the reply short and name the specific records.'
    )
    payload = {
        'model': GROK_MODEL,
        'instructions': instructions,
        'input': messages,
        'tools': TOOLS,
        'tool_choice': 'auto',
    }
    response = post_responses(api_key, payload)
    for _ in range(MAX_TOOL_ROUNDS):
        text, calls = _output_parts(response)
        if not calls:
            if text:
                return text
            raise GrokError('Grok did not return an answer.')
        outputs = []
        for call in calls:
            result = run_tool(user, call.get('name'), _call_arguments(call))
            outputs.append({
                'type': 'function_call_output',
                'call_id': call.get('call_id') or call.get('id'),
                'output': json.dumps(result),
            })
        response = post_responses(api_key, {
            'model': GROK_MODEL,
            'tools': TOOLS,
            'input': outputs,
            'previous_response_id': response.get('id'),
        })
    raise GrokError('Grok kept searching without finishing an answer.')
