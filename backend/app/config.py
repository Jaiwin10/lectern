"""Settings read from the project-level .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

# Best first. Each model has its own free allowance, so when one is used up the next takes over.
DEFAULT_MODELS = {
    "gemini": ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"),
    "openai": ("gpt-4.1",),
    "ollama": ("qwen3:8b",),
}
# Planning, judging sources and checking claims take many short calls, so they use a faster model.
# It also means the checker isn't the writer marking its own work.
DEFAULT_QC_MODELS = {"gemini": ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite")}  # the first is measured in docs/EVALUATION.md


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    llm_model: str
    qc_model: str
    llm_chain: tuple[str, ...]  # tried in order when a model's free allowance is used up or it is overloaded
    qc_chain: tuple[str, ...]
    gemini_api_key: str
    openai_api_key: str
    ollama_url: str
    tavily_api_key: str
    google_api_key: str
    openalex_api_key: str
    contact: str
    privacy_contact: str
    llm_rpm: int
    db_path: Path
    database_url: str
    job_backend: str
    redis_url: str
    student_port: int
    student_url: str
    google_client_id: str
    google_client_secret: str
    public_url: str
    allowed_emails: str


def _names(key: str) -> tuple[str, ...]:
    """One or more model names, separated by commas, best first."""
    return tuple(dict.fromkeys(n.strip() for n in _env(key).split(",") if n.strip()))


def database_url(url: str, db_path: Path) -> str:
    if not url:
        return f"sqlite:///{db_path}"
    # Hosting providers hand out postgres:// addresses. SQLAlchemy needs the driver named.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def load_settings() -> Settings:
    provider = _env("LLM_PROVIDER", "gemini").lower()
    writers = _names("LLM_MODEL") or DEFAULT_MODELS.get(provider, ("",))
    checkers = _names("QC_MODEL") or DEFAULT_QC_MODELS.get(provider) or writers
    db_path = Path(_env("DB_PATH") or "data/lessons.db")
    if not db_path.is_absolute():
        db_path = ROOT / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        rpm = int(_env("LLM_REQUESTS_PER_MINUTE", "0") or 0)
    except ValueError:
        rpm = 0
    try:
        student_port = int(_env("STUDENT_PORT", "8421"))
    except ValueError:
        student_port = 8421
    return Settings(
        llm_provider=provider,
        llm_model=writers[0],
        qc_model=checkers[0],
        llm_chain=writers,
        qc_chain=checkers,
        gemini_api_key=_env("GEMINI_API_KEY"),
        openai_api_key=_env("OPENAI_API_KEY"),
        ollama_url=_env("OLLAMA_URL", "http://localhost:11434").rstrip("/"),
        tavily_api_key=_env("TAVILY_API_KEY"),
        openalex_api_key=_env("OPENALEX_API_KEY"),
        contact=_env("RESEARCH_CONTACT"),
        privacy_contact=_env("PRIVACY_CONTACT")[:200],
        google_api_key=_env("GOOGLE_API_KEY") or _env("YOUTUBE_API_KEY"),
        llm_rpm=max(rpm, 0),
        db_path=db_path,
        database_url=database_url(_env("DATABASE_URL"), db_path),
        job_backend=_env("JOB_BACKEND", "thread").lower(),
        redis_url=_env("REDIS_URL", "redis://localhost:6379/0"),
        student_port=student_port,
        student_url=_env("STUDENT_URL").rstrip("/"),
        google_client_id=_env("GOOGLE_CLIENT_ID") if _env("GOOGLE_CLIENT_SECRET") else "",
        google_client_secret=_env("GOOGLE_CLIENT_SECRET"),
        # Render tells each service its own address.
        public_url=(_env("PUBLIC_URL") or _env("RENDER_EXTERNAL_URL") or f"http://localhost:{_env('PORT', '8420')}").rstrip("/"),
        allowed_emails=_env("ALLOWED_EMAILS"),
    )


settings = load_settings()
