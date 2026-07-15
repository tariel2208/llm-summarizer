"""
Retry/backoff məntiqini real şəbəkə çağırışı olmadan test edir.
Google-genai xəta siniflərini mock edərək rate-limit (429) və
auth (401) ssenarilərini simulyasiya edir.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from google.genai import errors as genai_errors  # noqa: E402

from src.llm_client import GeminiClient, LLMRequestError  # noqa: E402


def _make_client() -> GeminiClient:
    with patch("src.llm_client.genai.Client"):
        client = GeminiClient(
            api_key="fake-key-for-test",
            model="gemini-2.5-flash-lite",
            max_retries=2,
            base_backoff_seconds=0.01,  # test sürətli olsun deyə çox kiçik
            request_timeout_seconds=5,
        )
    return client


def _fake_response(text='{"ok": true}'):
    resp = MagicMock()
    resp.text = text
    resp.usage_metadata.prompt_token_count = 10
    resp.usage_metadata.candidates_token_count = 5
    return resp


def test_retries_on_rate_limit_then_succeeds():
    client = _make_client()

    rate_limit_error = genai_errors.ClientError(
        429, {"error": {"message": "rate limited"}}
    )
    call_sequence = [rate_limit_error, rate_limit_error, _fake_response()]

    def side_effect(*args, **kwargs):
        item = call_sequence.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    client._client.models.generate_content = MagicMock(side_effect=side_effect)

    with patch("time.sleep"):  # gözləməni real olaraq etmə
        result = client._generate_blocking(contents="test", config=MagicMock())

    assert result.attempt_count == 3, result.attempt_count
    assert result.prompt_tokens == 10
    print("✅ test_retries_on_rate_limit_then_succeeds keçdi")


def test_does_not_retry_on_auth_error():
    client = _make_client()

    auth_error = genai_errors.ClientError(401, {"error": {"message": "invalid api key"}})
    client._client.models.generate_content = MagicMock(side_effect=auth_error)

    try:
        with patch("time.sleep"):
            client._generate_blocking(contents="test", config=MagicMock())
        raised = False
    except LLMRequestError:
        raised = True

    assert raised, "401 xətası retry edilməməli və LLMRequestError atmalıdır"
    assert client._client.models.generate_content.call_count == 1, (
        "Auth xətasında YALNIZ 1 cəhd olmalıdır (retry yoxdur)"
    )
    print("✅ test_does_not_retry_on_auth_error keçdi")


def test_gives_up_after_max_retries():
    client = _make_client()  # max_retries=2 -> maksimum 3 cəhd

    server_error = genai_errors.ServerError(503, {"error": {"message": "overloaded"}})
    client._client.models.generate_content = MagicMock(side_effect=server_error)

    try:
        with patch("time.sleep"):
            client._generate_blocking(contents="test", config=MagicMock())
        raised = False
    except LLMRequestError:
        raised = True

    assert raised
    assert client._client.models.generate_content.call_count == 3, (
        client._client.models.generate_content.call_count
    )
    print("✅ test_gives_up_after_max_retries keçdi")


if __name__ == "__main__":
    test_retries_on_rate_limit_then_succeeds()
    test_does_not_retry_on_auth_error()
    test_gives_up_after_max_retries()
