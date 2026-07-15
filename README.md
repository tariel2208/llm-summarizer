# LM Əsaslı Tətbiq — Mətn Xülasələndirici (Gemini API)

Gemini API əsasında qurulmuş, strukturlaşdırılmış (JSON) çıxış verən mətn
xülasələndirmə tətbiqi. Prompt engineering, streaming, xəta idarəetməsi,
çıxış validasiyası və token/cost izləməsi daxildir.

## Xüsusiyyətlər

| Tələb | Harada həyata keçirilib |
|---|---|
| API inteqrasiyası, `.env`-də açar | `src/config.py`, `.env.example` |
| Strukturlaşdırılmış system+user prompt, few-shot | `src/prompts.py` |
| Streaming | `src/llm_client.py` (`--stream` bayrağı) |
| Xəta idarəetməsi + retry (rate limit, timeout, 5xx) | `src/llm_client.py` |
| JSON parsing/validasiya + korrupt cavab retry | `src/parser.py`, `src/summarizer.py` |
| Token/cost loglanması | `src/cost_tracker.py`, `logs/` |

## Quraşdırma

```bash
git clone <bu-repo-url>
cd llm-summarizer
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# .env faylını açıb GEMINI_API_KEY-i əlavə edin
# Pulsuz açar: https://aistudio.google.com/apikey
```

**VACIB:** `.env` faylı `.gitignore`-dadır və repository-yə commit
edilməməlidir. Yalnız `.env.example` (real açar OLMADAN) commit olunur.

## İstifadə

```bash
# Birbaşa mətn
python main.py --text "Uzun bir mətn buraya..." --style detailed

# Fayldan oxu
python main.py --file article.txt --style bullets

# stdin-dən oxu
cat article.txt | python main.py --stdin --style short

# Streaming ilə (cavab canlı konsola axır)
python main.py --file article.txt --style detailed --stream

# Nəticəni fayla yaz
python main.py --text "..." --out result.json
```

### Üslub seçimləri (`--style`)

- `short` — 1-2 cümləlik çox qısa xülasə
- `detailed` — 3-5 cümləlik ətraflı xülasə (default)
- `bullets` — bənd-bənd (bullet point) xülasə

## Arxitektura

```
main.py                  CLI giriş nöqtəsi
src/
  config.py               .env yükləmə, validasiya (API key yoxlanışı)
  prompts.py               System prompt + few-shot nümunələr + user prompt builder
  llm_client.py             Gemini API wrapper: streaming, retry/backoff, xəta təsnifatı
  parser.py                 JSON çıxarma (çoxqatlı) + pydantic validasiyası
  summarizer.py              Orkestrasiya: API-retry + JSON-format-retry ayrı idarə olunur
  cost_tracker.py            Token/cost hesablama və JSONL loglama
tests/
  test_parser.py             Malformed JSON edge-case testləri (9 ssenari)
  test_retry_logic.py        Rate-limit/auth/5xx retry məntiqi (mock, real şəbəkə YOX)
  test_cost_tracker.py       Cost hesablama və log yazma testləri
logs/sample_usage_log.jsonl  Nümunə cost/token log qeydləri
examples/sample_run.md       Nümunə sorğu/cavab transkripti (streaming, retry, JSON-retry daxil)
```

## Dizayn qərarları

### Prompt engineering
System prompt aydın rol, qəti JSON sxemi və qaydalar müəyyən edir. Bundan
əlavə, iki few-shot nümunə (Azərbaycan və İngilis dilində, fərqli
üslublarla) conversation history-yə model cavabı kimi əlavə olunur — bu,
modelin sadəcə format təsvirini oxumaq əvəzinə formatı "görməsini" təmin
edir və nəticədə format pozuntusu ehtimalını azaldır.

### Xəta idarəetməsi
`llm_client.py` xətaları üç kateqoriyaya bölür:
- **Retry ediləsi** (429 rate-limit, 5xx server xətaları, timeout/connection) →
  exponential backoff (+ jitter) ilə `MAX_RETRIES` dəfə təkrar cəhd
- **Retry edilməyəsi** (400/401/403 — səhv sorğu, etibarsız açar) → dərhal
  aydın mesajla `LLMRequestError` atılır, boş yerə gözləmə yoxdur
- **Naməlum xəta tipləri** → ehtiyat tədbiri kimi 1 dəfə retry edilir

### Strukturlaşdırılmış çıxışın validasiyası
Model **"həmişə təmiz JSON qaytaracaq" deyə fərz edilmir**. `parser.py`
üç qatlı çıxarma cəhdi edir (birbaşa `json.loads`, markdown fence təmizləmə,
mətn daxilində balanslaşdırılmış `{...}` axtarışı), sonra pydantic ilə
sxem validasiyası aparır. Hər hansı mərhələ uğursuz olarsa, `summarizer.py`
modelə **konkret səhv mesajı ilə** düzəliş tələbi göndərir və yenidən
cəhd edir (API-retry-dan tamamilə ayrı, çünki bu, şəbəkə deyil, məzmun
keyfiyyəti problemidir). Bax: `tests/test_parser.py` — 9 fərqli
"korrupt cavab" ssenarisi test olunur (markdown-a bükülmüş JSON, əlavə
izahat mətni, kəsilmiş/natamam JSON, tamamilə JSON olmayan mətn, çatışmayan
sahə, səhv tip).

### Cost/token izləməsi
Hər sorğudan sonra `usage_metadata`-dan token sayları oxunur, model üzrə
qiymət cədvəlinə (`PRICING_PER_MILLION_TOKENS`) əsasən dollar dəyəri
hesablanır və `logs/usage_log.jsonl`-a append edilir (JSON Lines —
asanlıqla `pandas`/`jq` ilə analiz edilə bilər). Sessiya sonunda konsolda
cəmi token və xərc göstərilir.

## Testlərin işlədilməsi

Bütün testlər real API çağırışı ETMİR (offline, mock-lanmış):

```bash
python tests/test_parser.py
python tests/test_cost_tracker.py
python tests/test_retry_logic.py
```

## Məlum məhdudiyyətlər

- Qiymət cədvəli (`src/cost_tracker.py`) 2026-cı il elanlarına əsaslanır;
  Google qiymətləri dəyişdikdə əl ilə yenilənməlidir — rəsmi mənbə:
  https://ai.google.dev/gemini-api/docs/pricing
- `response_mime_type="application/json"` model səviyyəsində format
  pozuntusunu azaldır, lakin qarantiya vermir — buna görə tətbiq səviyyəsində
  validasiya/retry hər zaman aktivdir (yuxarıya bax).
