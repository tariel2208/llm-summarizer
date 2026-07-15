#!/usr/bin/env python3
"""
CLI giriş nöqtəsi — mətn xülasələndirmə tətbiqi (Gemini API əsaslı).

İstifadə nümunələri:
  python main.py --text "Uzun mətn burada..." --style bullets
  python main.py --file article.txt --style short --stream
  echo "mətn" | python main.py --stdin --style detailed
"""

from __future__ import annotations

import argparse
import json
import sys

from src.config import ConfigError, load_settings
from src.cost_tracker import CostTracker
from src.llm_client import GeminiClient, LLMRequestError
from src.summarizer import SummarizationFailedError, summarize


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Gemini API əsaslı mətn xülasələndirici")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", type=str, help="Birbaşa mətn daxil et")
    source.add_argument("--file", type=str, help="Mətn faylının yolu")
    source.add_argument(
        "--stdin", action="store_true", help="Mətni standard input-dan oxu"
    )
    p.add_argument(
        "--style",
        choices=["short", "detailed", "bullets"],
        default="detailed",
        help="Xülasə üslubu (default: detailed)",
    )
    p.add_argument(
        "--stream", action="store_true", help="Cavabı canlı stream et (dəstəklənirsə)"
    )
    p.add_argument(
        "--out", type=str, default=None, help="Nəticəni JSON faylına yaz (opsional)"
    )
    return p.parse_args()


def load_input_text(args: argparse.Namespace) -> str:
    if args.text:
        return args.text
    if args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            return f.read()
    return sys.stdin.read()


def main() -> int:
    args = parse_args()

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[config xətası] {exc}", file=sys.stderr)
        return 1

    text = load_input_text(args).strip()
    if not text:
        print("[xəta] Boş mətn — xülasələndirmək üçün heç nə yoxdur.", file=sys.stderr)
        return 1

    client = GeminiClient(
        api_key=settings.api_key,
        model=settings.model,
        max_retries=settings.max_retries,
        base_backoff_seconds=settings.base_backoff_seconds,
        request_timeout_seconds=settings.request_timeout_seconds,
        max_output_tokens=settings.max_output_tokens,
    )
    cost_tracker = CostTracker(log_dir=settings.log_dir)

    try:
        response = summarize(
            client=client,
            cost_tracker=cost_tracker,
            text=text,
            style=args.style,
            stream=args.stream,
        )
    except LLMRequestError as exc:
        print(f"[API xətası] {exc}", file=sys.stderr)
        return 2
    except SummarizationFailedError as exc:
        print(f"[format xətası] {exc}", file=sys.stderr)
        return 3

    result_dict = response.result.model_dump()

    print("\n=== NƏTİCƏ ===")
    print(json.dumps(result_dict, ensure_ascii=False, indent=2))

    print("\n=== XƏRC / TOKEN MƏLUMATI ===")
    print(
        f"Model: {client.model} | Cəhd sayı: {response.attempt_count} | "
        f"Token (giriş/çıxış): {response.prompt_tokens}/{response.output_tokens} | "
        f"Təxmini xərc: ${response.estimated_cost_usd:.6f}"
    )

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result_dict, f, ensure_ascii=False, indent=2)
        print(f"\nNəticə yazıldı: {args.out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
