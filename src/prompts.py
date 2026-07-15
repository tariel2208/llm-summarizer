"""
Prompt engineering qatı.

Bu modul:
  1. Aydın rol/vəzifə/qaydalar/format təsviri olan SYSTEM prompt qurur.
  2. Few-shot nümunələr (input -> gözlənilən JSON output) təqdim edir ki,
     model formatı "görsün", sadəcə təsvir oxumasın.
  3. İstifadəçi mətnini və seçilmiş üslubu USER prompt-a strukturlu şəkildə yerləşdirir.

Dizayn qərarı: JSON sxemi HƏM system prompt-da söz ilə izah olunur, HƏM DƏ
konkret nümunələrlə göstərilir (few-shot) — bu, modelin format pozuntusu
ehtimalını azaldır, amma parser.py yenə də "təmiz JSON" fərziyyəsi qurmur
və hər cavabı validasiya edir.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SummaryStyle = Literal["short", "detailed", "bullets"]

_STYLE_DESCRIPTIONS: dict[SummaryStyle, str] = {
    "short": "1-2 cümlədən ibarət çox qısa xülasə",
    "detailed": "3-5 cümlədən ibarət ətraflı xülasə, əsas kontekst itirilmədən",
    "bullets": "5-7 bənddən ibarət, hər bənd bir əsas fikri əks etdirən siyahı formatlı xülasə",
}

JSON_SCHEMA_DESCRIPTION = """{
  "title": string,          // mətnin qısa, təsviri başlığı (max 10 söz)
  "summary": string,        // istənilən üsluba uyğun əsas xülasə mətni
  "key_points": string[],   // 3-7 əsas fikir, hər biri qısa cümlə
  "language": string,       // aşkar edilmiş mənbə dilinin ISO 639-1 kodu (məs. "az", "en")
  "word_count_original": integer // orijinal mətnin təxmini söz sayı
}"""

SYSTEM_PROMPT = f"""Sən peşəkar mətn xülasələndirmə köməkçisisən.

VƏZİFƏN:
İstifadəçinin göndərdiyi mətni oxu və onu dəqiq, qərəzsiz, məlumatlandırıcı
şəkildə xülasə et. Faktları əlavə etmə, uydurma, yalnız mətndə olan
məlumata əsaslan.

ÇIXIŞ FORMATI (MÜTLƏQ):
Cavabın YALNIZ və YALNIZ aşağıdakı sxemə uyğun tək bir JSON obyekti olmalıdır.
Heç bir izahat, giriş cümləsi, markdown kod bloku (```), yaxud JSON-dan
kənar mətn ƏLAVƏ ETMƏ. Cavab '{{' ilə başlamalı və '}}' ilə bitməlidir.

JSON sxemi:
{JSON_SCHEMA_DESCRIPTION}

QAYDALAR:
- "key_points" massivində unikal, bir-birini təkrarlamayan fikirlər olmalıdır.
- Əgər mətn çox qısadırsa (məs. 1 cümlə), "key_points" 1 elementdən ibarət ola bilər.
- "summary" sahəsi seçilmiş üsluba uyğun formatlaşdırılmalıdır.
- Girişdəki dil nə olursa olsun, "title" və "summary" HƏMİN DİLDƏ yazılmalıdır
  (tərcümə etmə, sadəcə xülasələndir).
"""

# Few-shot nümunələr: modelin format və keyfiyyət gözləntisini "görməsi" üçün.
_FEW_SHOT_EXAMPLES = [
    {
        "style": "short",
        "input": (
            "Süni intellekt sahəsində son illərdə böyük dil modelləri (LLM) "
            "mətn generasiyası, tərcümə və kod yazılması kimi tapşırıqlarda "
            "insan səviyyəsinə yaxın nəticələr göstərir. Lakin bu modellər "
            "böyük hesablama resursları tələb edir və bəzən yanlış məlumat "
            "generasiya edə bilir ki, bu da 'hallüsinasiya' adlanır."
        ),
        "output": {
            "title": "Böyük Dil Modellərinin İmkanları və Məhdudiyyətləri",
            "summary": (
                "Böyük dil modelləri mətn, tərcümə və kod tapşırıqlarında insan "
                "səviyyəsinə yaxınlaşıb, lakin yüksək resurs tələbi və "
                "hallüsinasiya riski əsas problemlərdir."
            ),
            "key_points": [
                "LLM-lər mətn generasiyası və tərcümədə güclü nəticələr göstərir",
                "Böyük hesablama resursları tələb olunur",
                "Model bəzən yanlış (hallüsinasiya) məlumat verə bilər",
            ],
            "language": "az",
            "word_count_original": 46,
        },
    },
    {
        "style": "bullets",
        "input": (
            "The company reported a 15% increase in quarterly revenue, driven "
            "mainly by strong demand in the cloud services division. However, "
            "operating costs also rose by 9% due to increased hiring and "
            "infrastructure investments. Management remains optimistic about "
            "next quarter, citing a growing pipeline of enterprise clients."
        ),
        "output": {
            "title": "Quarterly Revenue Growth Amid Rising Costs",
            "summary": (
                "- Revenue grew 15% quarter-over-quarter\n"
                "- Growth was driven by the cloud services division\n"
                "- Operating costs increased 9% due to hiring and infrastructure\n"
                "- Management is optimistic citing a growing enterprise pipeline"
            ),
            "key_points": [
                "Quarterly revenue up 15%",
                "Cloud services division is the main growth driver",
                "Operating costs up 9% from hiring and infrastructure spend",
                "Management optimistic due to enterprise client pipeline",
            ],
            "language": "en",
            "word_count_original": 55,
        },
    },
]


def _format_example_as_turns(example: dict) -> list[dict]:
    """Bir few-shot nümunəsini user/model dialoq cütünə çevirir."""
    import json

    user_text = (
        f"[Üslub: {example['style']}]\n\nMətn:\n{example['input']}"
    )
    model_text = json.dumps(example["output"], ensure_ascii=False, indent=2)
    return [
        {"role": "user", "text": user_text},
        {"role": "model", "text": model_text},
    ]


def build_few_shot_turns() -> list[dict]:
    """Bütün few-shot nümunələrini dialoq tarixçəsi kimi qaytarır."""
    turns: list[dict] = []
    for ex in _FEW_SHOT_EXAMPLES:
        turns.extend(_format_example_as_turns(ex))
    return turns


@dataclass(frozen=True)
class SummarizationRequest:
    text: str
    style: SummaryStyle = "detailed"

    def build_user_prompt(self) -> str:
        style_desc = _STYLE_DESCRIPTIONS[self.style]
        return (
            f"[Üslub: {self.style} — {style_desc}]\n\n"
            f"Aşağıdakı mətni yuxarıda göstərilən JSON formatında xülasələndir:\n\n"
            f"---\n{self.text.strip()}\n---"
        )
