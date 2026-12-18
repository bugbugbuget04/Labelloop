"""M5: the Claude labeler, tested WITHOUT calling Claude (no key, no cost).
A fake `messages.create` stands in for the real API."""
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.labelers import ClaudeLabeler, LabelerUnavailable

LABELS = ["billing", "bug"]


def labeler_returning(create):
    labeler = ClaudeLabeler(api_key="test-key", model="claude-haiku-5-5")
    labeler.client = SimpleNamespace(messages=SimpleNamespace(create=create))
    return labeler


def reply(text, stop_reason="end_turn"):
    return SimpleNamespace(stop_reason=stop_reason,
                           content=[SimpleNamespace(type="text", text=text)])


def test_good_answer_is_returned():
    seen = {}

    def create(**kwargs):
        seen.update(kwargs)
        return reply('{"label": "bug", "confidence": 0.9}')

    assert labeler_returning(create).label("app crashed", LABELS) == ("bug", 0.9)
    # Claude may only answer with one of this project's labels
    schema = seen["output_config"]["format"]["schema"]
    assert schema["properties"]["label"]["enum"] == LABELS
    assert seen["model"] == "claude-haiku-5-5"


@pytest.mark.parametrize("bad", [
    reply("not json"),
    reply('{"label": "bug"}'),
    reply('{"label": "bug", "confidence": 0.9}', stop_reason="refusal"),
])
def test_bad_answers_become_none(bad):
    assert labeler_returning(lambda **_: bad).label("x", LABELS) is None


def test_service_down_raises_labeler_unavailable():
    def create(**_):
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))

    with pytest.raises(LabelerUnavailable):
        labeler_returning(create).label("x", LABELS)
