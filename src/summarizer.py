"""
Əsas orkestrasiya qatı — bütün hissələri (prompt, LLM client, parser,
cost tracker) bir araya gətirir.

İKİ SƏVİYYƏLİ RETRY MEXANİZMİ:
  1) Şəbəkə/API səviyyəsi retry -> llm_client.py daxilində (rate limit, 5xx, timeout)
  2) Format/validasiya səviyyəsi retry -> BURADA: əgər model JSON-u pozursa,
     ona konkret səhv mesajı ilə "əvvəlki cavabın etibarsız idi, düzəlt"
     tələbi göndərilir və yenidən cəhd edilir. Bu, sırf API xətası deyil,
     MƏZMUN keyfiyyəti problemidir, ona görə ayrı idarə olunur.
"""

from __future__ import annotations

from dataclasses import dataclass

from google.genai import types

from .cost_tracker import CostTracker
from .llm_client import GeminiClient, LLMRequestError
from .parser import ParsingError, SummaryOutput, parse_and_validate
from .prompts import SummarizationRequest, SYSTEM_PROMPT, build_few_shot_turns


class SummarizationFailedError(Exception):
    pass


@dataclass
class SummarizationResponse:
    result: SummaryOutput
    prompt_tokens: int
    output_tokens: int
    attempt_count: int
    estimated_cost_usd: float


def _to_content_turns(text_turns: list[dict]) -> list[types.Content]:
    turns = []
    for turn in text_turns:
        role = "model" if turn["role"] == "model" else "user"
        turns.append(types.Content(role=role, parts=[types.Part(text=turn["text"])]))
    return turns


def summarize(
    client: GeminiClient,
    cost_tracker: CostTracker,
    text: str,
    style: str = "detailed",
    stream: bool = False,
    max_json_retries: int = 2,
) -> SummarizationResponse:
    request = SummarizationRequest(text=text, style=style)  # type: ignore[arg-type]

    few_shot_turns = _to_content_turns(build_few_shot_turns())
    user_turn = types.Content(
        role="user", parts=[types.Part(text=request.build_user_prompt())]
    )
    contents: list[types.Content] = [*few_shot_turns, user_turn]

    last_parse_error: ParsingError | None = None
    total_prompt_tokens = 0
    total_output_tokens = 0
    total_attempts = 0

    for json_attempt in range(max_json_retries + 1):
        try:
            gen_result = client.generate(
                system_instruction=SYSTEM_PROMPT,
                contents=contents,
                stream=stream,
            )
        except LLMRequestError:
            # API səviyyəsində artıq bütün retry-lar tükənib — daha yuxarı ötür
            raise

        total_prompt_tokens += gen_result.prompt_tokens
        total_output_tokens += gen_result.output_tokens
        total_attempts += gen_result.attempt_count

        try:
            parsed = parse_and_validate(gen_result.text)
            record = cost_tracker.record(
                model=client.model,
                prompt_tokens=total_prompt_tokens,
                output_tokens=total_output_tokens,
                attempt_count=total_attempts,
                style=style,
            )
            return SummarizationResponse(
                result=parsed,
                prompt_tokens=total_prompt_tokens,
                output_tokens=total_output_tokens,
                attempt_count=total_attempts,
                estimated_cost_usd=record.estimated_cost_usd,
            )
        except ParsingError as exc:
            last_parse_error = exc
            print(
                f"[parse] JSON validasiyası uğursuz oldu (cəhd "
                f"{json_attempt + 1}/{max_json_retries + 1}): {exc}"
            )
            # Modelə düzəliş tələbi göndəririk — natamam/səhv cavabını
            # dialoq tarixçəsinə əlavə edib konkret səhvi bildiririk.
            contents.append(
                types.Content(role="model", parts=[types.Part(text=gen_result.text)])
            )
            contents.append(
                types.Content(
                    role="user",
                    parts=[
                        types.Part(
                            text=(
                                "Əvvəlki cavabın etibarsız idi: "
                                f"{exc}. Yalnız düzgün formatlı, tam JSON obyekti "
                                "qaytar. Heç bir əlavə mətn, izahat və ya markdown olmasın."
                            )
                        )
                    ],
                )
            )
            continue

    # Bütün JSON-düzəliş cəhdləri tükəndi
    cost_tracker.record(
        model=client.model,
        prompt_tokens=total_prompt_tokens,
        output_tokens=total_output_tokens,
        attempt_count=total_attempts,
        style=style,
    )
    raise SummarizationFailedError(
        f"{max_json_retries + 1} cəhddən sonra da etibarlı JSON alınmadı. "
        f"Son xəta: {last_parse_error}"
    )
