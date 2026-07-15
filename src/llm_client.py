"""
Gemini API üçün nazik client qatı.

Məsuliyyətlər:
  - Doğru request qurmaq (system_instruction, contents, generation config)
  - Streaming VƏ non-streaming cavabları dəstəkləmək
  - Xəta idarəetməsi: rate limit (429), server xətaları (5xx), timeout,
    şəbəkə xətaları -> exponential backoff ilə retry
  - Retry edilməyəcək xətaları (401/403/400 — auth/invalid request) sürətlə
    aşkarlayıb istifadəçiyə aydın mesajla ötürmək
  - Token istifadəsi (usage_metadata) məlumatını çağıran tərəfə qaytarmaq
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Iterable

from google import genai
from google.genai import types
from google.genai import errors as genai_errors


class LLMRequestError(Exception):
    """Bütün retry cəhdləri tükəndikdən sonra atılan son xəta."""


# Bu HTTP statuslar müvəqqəti sayılır və retry edilə bilər.
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


@dataclass
class GenerationResult:
    text: str
    prompt_tokens: int
    output_tokens: int
    attempt_count: int


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        max_retries: int = 3,
        base_backoff_seconds: float = 1.5,
        request_timeout_seconds: float = 30.0,
        max_output_tokens: int = 1024,
    ):
        # httpx timeout millisaniyə ilə gözlənilir (google-genai http_options)
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(request_timeout_seconds * 1000)),
        )
        self.model = model
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self.max_output_tokens = max_output_tokens

    def _build_config(
        self, system_instruction: str, temperature: float = 0.3
    ) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=self.max_output_tokens,
            # JSON MIME tipi ilk müdafiə xəttidir. Bu, model səviyyəsində
            # format pozuntusu ehtimalını azaldır, LAKİN parser.py yenə də
            # cavabı validasiya edir — bu qarantiya DEYİL, yalnız köməkdir.
            response_mime_type="application/json",
        )

    def _classify_and_maybe_raise(self, exc: Exception, attempt: int) -> bool:
        """
        True qaytarırsa -> retry etməyə dəyər.
        False qaytarırsa -> çağıran tərəf dərhal LLMRequestError atmalıdır.
        """
        status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)

        if isinstance(exc, genai_errors.ClientError):
            if status_code in _RETRYABLE_STATUS_CODES:
                return True
            # 400/401/403/404 kimi xətalar təkrar cəhdlə düzəlmir
            raise LLMRequestError(
                f"API sorğusu rədd edildi (status={status_code}): {exc}. "
                "API açarını, model adını və ya sorğu formatını yoxlayın."
            ) from exc

        if isinstance(exc, genai_errors.ServerError):
            return True  # 5xx -> müvəqqəti, retry edilə bilər

        if isinstance(exc, (TimeoutError, ConnectionError)):
            return True

        # Naməlum xəta tipi: bir dəfə retry etməyə icazə ver, sonra ötür
        return attempt < 1

    def _sleep_backoff(self, attempt: int) -> None:
        delay = self.base_backoff_seconds * (2 ** attempt) + random.uniform(0, 0.5)
        time.sleep(delay)

    def _run_with_retry(self, call_fn):
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return call_fn(), attempt + 1
            except Exception as exc:  # noqa: BLE001 - geniş tutub təsnif edirik
                last_exc = exc
                should_retry = self._classify_and_maybe_raise(exc, attempt)
                if not should_retry or attempt == self.max_retries:
                    break
                wait = self.base_backoff_seconds * (2 ** attempt)
                print(
                    f"[retry] cəhd {attempt + 1}/{self.max_retries} uğursuz oldu "
                    f"({exc.__class__.__name__}), {wait:.1f}s gözlənilir..."
                )
                self._sleep_backoff(attempt)

        raise LLMRequestError(
            f"{self.max_retries + 1} cəhddən sonra API sorğusu uğursuz oldu: {last_exc}"
        ) from last_exc

    def generate(
        self,
        system_instruction: str,
        contents: list[types.Content] | list[dict] | str,
        stream: bool = False,
        temperature: float = 0.3,
    ) -> GenerationResult:
        config = self._build_config(system_instruction, temperature)

        if stream:
            return self._generate_streaming(contents, config)
        return self._generate_blocking(contents, config)

    def _generate_blocking(self, contents, config) -> GenerationResult:
        def _call():
            return self._client.models.generate_content(
                model=self.model, contents=contents, config=config
            )

        response, attempts = self._run_with_retry(_call)
        usage = response.usage_metadata
        return GenerationResult(
            text=response.text or "",
            prompt_tokens=getattr(usage, "prompt_token_count", 0) or 0,
            output_tokens=getattr(usage, "candidates_token_count", 0) or 0,
            attempt_count=attempts,
        )

    def _generate_streaming(self, contents, config) -> GenerationResult:
        collected_chunks: list[str] = []
        final_usage = {"prompt_token_count": 0, "candidates_token_count": 0}

        def _call():
            collected_chunks.clear()
            stream: Iterable = self._client.models.generate_content_stream(
                model=self.model, contents=contents, config=config
            )
            for chunk in stream:
                if chunk.text:
                    collected_chunks.append(chunk.text)
                    print(chunk.text, end="", flush=True)
                if getattr(chunk, "usage_metadata", None):
                    final_usage["prompt_token_count"] = (
                        chunk.usage_metadata.prompt_token_count or 0
                    )
                    final_usage["candidates_token_count"] = (
                        chunk.usage_metadata.candidates_token_count or 0
                    )
            print()  # streaming sonunda yeni sətir
            return None

        _, attempts = self._run_with_retry(_call)
        return GenerationResult(
            text="".join(collected_chunks),
            prompt_tokens=final_usage["prompt_token_count"],
            output_tokens=final_usage["candidates_token_count"],
            attempt_count=attempts,
        )
