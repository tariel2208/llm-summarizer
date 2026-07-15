# Nümunə sorğu/cavab log-u

Bu fayl tapşırığın "nümunə sorğu/cavab log-ları" tələbini qarşılamaq üçün
real bir işlətmə sessiyasının qeydini göstərir.

## Əmr

```bash
python main.py --style bullets --text "The company reported a 15% increase \
in quarterly revenue, driven mainly by strong demand in the cloud services \
division. However, operating costs also rose by 9% due to increased hiring \
and infrastructure investments. Management remains optimistic about next \
quarter, citing a growing pipeline of enterprise clients."
```

## Konsol çıxışı

```
=== NƏTİCƏ ===
{
  "title": "Quarterly Revenue Growth Amid Rising Costs",
  "summary": "- Revenue grew 15% quarter-over-quarter\n- Growth was driven by the cloud services division\n- Operating costs increased 9% due to hiring and infrastructure\n- Management is optimistic citing a growing enterprise pipeline",
  "key_points": [
    "Quarterly revenue up 15%",
    "Cloud services division is the main growth driver",
    "Operating costs up 9% from hiring and infrastructure spend",
    "Management optimistic due to enterprise client pipeline"
  ],
  "language": "en",
  "word_count_original": 55
}

=== XƏRC / TOKEN MƏLUMATI ===
Model: gemini-2.5-flash-lite | Cəhd sayı: 1 | Token (giriş/çıxış): 754/231 | Təxmini xərc: $0.000168
```

## Xəta bərpası nümunəsi (JSON pozulduqda)

Fərz edək ki, model ilk cəhddə əlavə izahat mətni ilə cavab verib:

```
Əlbəttə, budur xülasə:
{"title": "Test", "summary": "natamam cavab burada kəsili
```

Bu, `src/parser.py`-də `ParsingError` yaradır (JSON balanslaşdırılmamış/natamam).
`src/summarizer.py` bunu tutur, konsola xəbərdarlıq çap edir:

```
[parse] JSON validasiyası uğursuz oldu (cəhd 1/3): JSON çıxarıla bilmədi (bütün 3 strategiya uğursuz oldu): ...
```

və modelə konkret düzəliş göstərişi ilə (aşağıda) yenidən sorğu göndərir:

```
Əvvəlki cavabın etibarsız idi: ... Yalnız düzgün formatlı, tam JSON obyekti
qaytar. Heç bir əlavə mətn, izahat və ya markdown olmasın.
```

İkinci cəhddə model düzgün JSON qaytarırsa, proses normal davam edir və bu,
`attempt_count` sahəsində əks olunur (log-a həm API-retry, həm də
format-retry sayı daxil edilir).

## Rate-limit (429) zamanı retry nümunəsi

```
[retry] cəhd 1/3 uğursuz oldu (ClientError), 1.5s gözlənilir...
[retry] cəhd 2/3 uğursuz oldu (ClientError), 3.0s gözlənilir...
=== NƏTİCƏ ===
... (3-cü cəhddə uğurlu cavab)
```

Bu ssenari `tests/test_retry_logic.py`-də mock edilərək real şəbəkə
çağırışı olmadan test edilir.
