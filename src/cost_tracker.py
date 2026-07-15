"""
Token istifadəsi və maliyyət (cost) izləmə modulu.

Hər sorğudan sonra Gemini API-dən qayıdan `usage_metadata` oxunur
(prompt_token_count, candidates_token_count) və qiymət cədvəlinə əsasən
təxmini dollar dəyəri hesablanır. Nəticələr:
  1) konsola qısa xülasə kimi çap olunur
  2) logs/usage_log.jsonl faylına append (JSON Lines) formatında yazılır

QEYD: Qiymətlər 2026-cı ilin qiymət elanlarına əsaslanır və dəyişə bilər.
Dəqiq/cari qiymətlər üçün https://ai.google.dev/gemini-api/docs/pricing
yoxlanılmalıdır. Naməlum model üçün mühafizəkar defolt qiymət istifadə olunur.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass

# $ per 1,000,000 token (input, output). Mənbə: rəsmi Gemini API pricing (2026).
PRICING_PER_MILLION_TOKENS: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.0-flash-lite": (0.075, 0.30),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-3.5-flash": (1.50, 9.00),
    "gemini-3.1-pro": (2.00, 12.00),
}
_DEFAULT_PRICING = (0.50, 3.00)  # naməlum model üçün mühafizəkar təxmin


@dataclass
class UsageRecord:
    timestamp: str
    model: str
    prompt_tokens: int
    output_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    attempt_count: int
    style: str


def estimate_cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    input_rate, output_rate = PRICING_PER_MILLION_TOKENS.get(model, _DEFAULT_PRICING)
    cost = (prompt_tokens / 1_000_000) * input_rate + (output_tokens / 1_000_000) * output_rate
    return round(cost, 6)


class CostTracker:
    def __init__(self, log_dir: str = "logs"):
        self.log_dir = log_dir
        os.makedirs(self.log_dir, exist_ok=True)
        self.log_path = os.path.join(self.log_dir, "usage_log.jsonl")
        self.session_total_cost = 0.0
        self.session_total_tokens = 0

    def record(
        self,
        model: str,
        prompt_tokens: int,
        output_tokens: int,
        attempt_count: int,
        style: str,
    ) -> UsageRecord:
        total_tokens = prompt_tokens + output_tokens
        cost = estimate_cost_usd(model, prompt_tokens, output_tokens)

        record = UsageRecord(
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%S"),
            model=model,
            prompt_tokens=prompt_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=cost,
            attempt_count=attempt_count,
            style=style,
        )

        self.session_total_cost += cost
        self.session_total_tokens += total_tokens

        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")

        return record

    def print_summary(self, record: UsageRecord) -> None:
        print(
            f"[cost] model={record.model} | tokens(in/out/total)="
            f"{record.prompt_tokens}/{record.output_tokens}/{record.total_tokens} "
            f"| təxmini xərc=${record.estimated_cost_usd:.6f} "
            f"| cəhd sayı={record.attempt_count}"
        )
        print(
            f"[cost] sessiya cəmi: {self.session_total_tokens} token, "
            f"${self.session_total_cost:.6f}"
        )
