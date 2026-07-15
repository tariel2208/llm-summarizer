"""
Parser.py üçün unit testlər — xüsusilə "model təmiz JSON qaytarmır"
edge-case-lərinə fokuslanır (tapşırığın keyfiyyət yoxlaması buna görə tələb edir).

Şəbəkə/API çağırışı YOXDUR — sırf parsing/validasiya məntiqi test olunur.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.parser import ParsingError, parse_and_validate  # noqa: E402

VALID_JSON = """{
  "title": "Test Başlığı",
  "summary": "Bu bir test xülasəsidir.",
  "key_points": ["Fikir 1", "Fikir 2"],
  "language": "az",
  "word_count_original": 42
}"""

CASES = {
    "clean_json": (VALID_JSON, True),
    "wrapped_in_markdown_fence": (f"```json\n{VALID_JSON}\n```", True),
    "with_preamble_text": (f"Əlbəttə, budur xülasə:\n\n{VALID_JSON}\n\nÜmid edirəm faydalı olub!", True),
    "with_trailing_text": (f"{VALID_JSON}\n\nBaşqa sualınız var?", True),
    "truncated_json": ('{"title": "Test", "summary": "natamam mətn burada kəsili', False),
    "not_json_at_all": ("Bağışlayın, mən bu sorğunu icra edə bilmirəm.", False),
    "missing_required_field": (
        '{"title": "Test", "key_points": ["a"], "language": "az", "word_count_original": 5}',
        False,
    ),
    "wrong_type_for_field": (
        '{"title": "Test", "summary": "xülasə", "key_points": "should be a list, not string", '
        '"language": "az", "word_count_original": 5}',
        False,
    ),
    "empty_string": ("", False),
}


def run() -> None:
    passed = 0
    failed = 0
    for name, (raw, should_succeed) in CASES.items():
        try:
            result = parse_and_validate(raw)
            ok = should_succeed
            status = "OK" if ok else "GÖZLƏNİLMƏYƏN UĞUR"
        except ParsingError:
            ok = not should_succeed
            status = "OK (gözlənilən rədd)" if ok else "GÖZLƏNİLMƏYƏN RƏDD"

        marker = "✅" if ok else "❌"
        print(f"{marker} {name}: {status}")
        if ok:
            passed += 1
        else:
            failed += 1

    print(f"\n{passed} keçdi, {failed} uğursuz oldu (cəmi {len(CASES)})")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    run()
