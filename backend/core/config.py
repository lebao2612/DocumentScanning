import os
from pathlib import Path
from typing import List
from dotenv import load_dotenv

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH)
load_dotenv()


def _parse_origins(raw: str) -> List[str]:
    cleaned = [o.strip().rstrip("/") for o in (raw or "").split(",") if o.strip()]
    return cleaned or ["*"]


class Settings:
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    PORT: int = int(os.getenv("PORT", 8000))

    # CORS: set comma-separated origins in production, e.g. "https://my-app.vercel.app,http://localhost:3000"
    ALLOWED_ORIGINS: List[str] = _parse_origins(os.getenv("ALLOWED_ORIGINS", "*"))

    # Per-IP Rate Limits for AI endpoints (/api/scan, /api/convert, /api/optimize-layout)
    RATE_LIMIT_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", 5))
    RATE_LIMIT_PER_DAY: int = int(os.getenv("RATE_LIMIT_PER_DAY", 25))

    # Memory & Concurrency guards calibrated for Render Free Tier (512 MB RAM)
    MAX_CONCURRENT_AI_JOBS: int = int(os.getenv("MAX_CONCURRENT_AI_JOBS", 2))
    MAX_TOTAL_UPLOAD_MB: int = int(os.getenv("MAX_TOTAL_UPLOAD_MB", 35))
    MAX_DOC_FILE_MB: int = int(os.getenv("MAX_DOC_FILE_MB", 30))
    MAX_IMAGE_FILE_MB: int = int(os.getenv("MAX_IMAGE_FILE_MB", 8))
    MAX_IMAGE_FILES: int = int(os.getenv("MAX_IMAGE_FILES", 15))


settings = Settings()
