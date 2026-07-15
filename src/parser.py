"""
Strukturlaşdırılmış çıxış parsing/validasiya qatı.

VACIB DİZAYN PRİNSİPİ: Model "həmişə təmiz JSON qaytaracaq" deyə FƏRZ
EDİLMİR. LLM cavabı bunlardan istənilən biri ola bilər:
  - Təmiz JSON:                    {"title": "...", ...}
  - Markdown kod bloku içində:     ```json\n{...}\n```
  - Ətrafında izahat mətni ilə:    "Əlbəttə, budur xülasə:\n{...}\n Ümid edirəm faydalı olar."
  - Natamam/kəsilmiş JSON:         {"title": "...", "summary": "...
  - Tamamilə səhv struktur:        sadə mətn, heç JSON olmayan

Bu modul bütün bu halları tuta bilən çoxqatlı extraction + pydantic
validasiyası tətbiq edir və uğursuz olduqda aydın `ParsingError` atır ki,
çağıran tərəf (llm_client.py) retry/korrektiv sorğu məntiqini işə sala bilsin.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError


class ParsingError(Exception):
    """JSON çıxarma və ya sxem validasiyası uğursuz olduqda atılır."""

    def __init__(self, message: str, raw_text: str):
        super().__init__(message)
        self.raw_text = raw_text


class SummaryOutput(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    summary: str = Field(..., min_length=1)
    key_points: list[str] = Field(..., min_length=1, max_length=15)
    language: str = Field(..., min_length=2, max_length=10)
    word_count_original: int = Field(..., ge=0)


_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def _strip_code_fences(text: str) -> str:
    match = _CODE_FENCE_RE.search(text)
    return match.group(1) if match else text


def _extract_balanced_json_object(text: str) -> str | None:
    """
    Mətn daxilində ilk balanslaşdırılmış {...} blokunu tapır.
    Modelin JSON-dan əvvəl/sonra əlavə mətn yazdığı hallar üçün lazımdır.
    """
    start = text.find("{")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]

    return None  # heç vaxt bağlanmayıb -> kəsilmiş/natamam JSON


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """
    Çoxqatlı JSON çıxarma strategiyası:
      1) Birbaşa json.loads sınanır (ən ideal hal)
      2) Markdown kod blokları təmizlənir, yenidən sınanır
      3) Mətn daxilində balanslaşdırılmış {...} axtarılır
    Hamısı uğursuz olarsa ParsingError atılır.
    """
    candidates = [raw_text.strip()]

    stripped = _strip_code_fences(raw_text).strip()
    if stripped != candidates[0]:
        candidates.append(stripped)

    balanced = _extract_balanced_json_object(stripped)
    if balanced:
        candidates.append(balanced)

    last_error: Exception | None = None
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_error = exc
            continue

    raise ParsingError(
        f"JSON çıxarıla bilmədi (bütün {len(candidates)} strategiya uğursuz oldu): {last_error}",
        raw_text=raw_text,
    )


def parse_and_validate(raw_text: str) -> SummaryOutput:
    """
    Xam LLM mətnini götürüb SummaryOutput-a çevirir.
    Uğursuzluqda ParsingError atır (extraction VƏ ya schema validasiyası
    xətası — hər ikisi eyni exception tipi ilə, mesajda fərqləndirilir).
    """
    data = extract_json_object(raw_text)  # ParsingError-u özü atır lazım olsa

    try:
        return SummaryOutput.model_validate(data)
    except ValidationError as exc:
        raise ParsingError(
            f"JSON çıxarıldı, lakin gözlənilən sxemə uyğun deyil: {exc}",
            raw_text=raw_text,
        ) from exc
