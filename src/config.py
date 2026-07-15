"""
Konfiqurasiya modulu.

API açarı VƏ HEÇ BİR HƏSSAS MƏLUMAT bu fayl daxilində hardcode edilmir.
Bütün dəyərlər .env faylından (və ya real environment variable-lardan)
`python-dotenv` vasitəsilə yüklənir. Repo-ya .env faylı YÜKLƏNMİR
(.gitignore-a bax), yalnız .env.example nümunə kimi saxlanılır.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

# .env faylını layihə kökündən yükləyir (yalnız local development üçün faydalıdır,
# production-da real env var-lar istənilən halda üstünlük təşkil edir)
load_dotenv()


class ConfigError(RuntimeError):
    """Konfiqurasiya (məs. çatışmayan API key) səhvləri üçün."""


@dataclass(frozen=True)
class Settings:
    api_key: str
    model: str
    max_retries: int
    base_backoff_seconds: float
    request_timeout_seconds: float
    max_output_tokens: int
    log_dir: str


def load_settings() -> Settings:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ConfigError(
            "GEMINI_API_KEY tapılmadı. .env faylını .env.example əsasında "
            "yaradın və öz Gemini API açarınızı əlavə edin. "
            "(https://aistudio.google.com/apikey ünvanından pulsuz əldə edə bilərsiniz)"
        )

    return Settings(
        api_key=api_key,
        model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite"),
        max_retries=int(os.getenv("MAX_RETRIES", "3")),
        base_backoff_seconds=float(os.getenv("BASE_BACKOFF_SECONDS", "1.5")),
        request_timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "30")),
        max_output_tokens=int(os.getenv("MAX_OUTPUT_TOKENS", "1024")),
        log_dir=os.getenv("LOG_DIR", "logs"),
    )
