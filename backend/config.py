"""Central configuration for ClinGuard AI (offline / on-premise only).

Every value can be overridden through environment variables so the same code
runs on a doctor's desktop, in the on-premise LAN compose stack, and in tests.
No setting in this module ever points to a third-party cloud service.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Tuple


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_list(name: str, default: str) -> Tuple[str, ...]:
    raw = os.getenv(name, default)
    return tuple(item.strip() for item in raw.split(",") if item.strip())


# Reason codes accepted by /api/override-log (doctor must justify every override).
ALLOWED_REASON_CODES: Tuple[str, ...] = (
    "BENEFIT_OUTWEIGHS_RISK",
    "PREVIOUSLY_TOLERATED",
    "NO_SAFER_ALTERNATIVE",
    "PATIENT_CONDITION_REQUIRES",
    "DOSE_ADJUSTED_AND_MONITORED",
    "OTHER",
)

# Safety engine constants (deterministic, never delegated to an LLM).
PEDIATRIC_DOSE_TOLERANCE = 0.15  # allowed deviation around pediatric mg/kg/day target
RENAL_CRITICAL_RATIO = 0.5  # CrCl < 50% of the drug threshold escalates WARNING -> CRITICAL


@dataclass(frozen=True)
class Settings:
    app_name: str = "ClinGuard AI"
    app_version: str = "1.0.0"
    mode: str = "offline"

    # --- PostgreSQL (on-premise) -------------------------------------------
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg2://clinguard:clinguard@localhost:5433/clinguard",
        )
    )

    # --- HTTP / CORS --------------------------------------------------------
    cors_origins: Tuple[str, ...] = field(
        default_factory=lambda: _env_list(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:4173,http://127.0.0.1:4173",
        )
    )

    # --- Local LLM (llama.cpp server, OpenAI-compatible) ---------------------
    # "mock"  -> deterministic rule-based extractor (demo & tests, no weights)
    # "local" -> POST {llm_base_url}/chat/completions on localhost / LAN only
    llm_mode: str = field(default_factory=lambda: os.getenv("LLM_MODE", "mock").strip().lower())
    llm_base_url: str = field(
        default_factory=lambda: os.getenv("LLM_BASE_URL", "http://localhost:8080/v1").rstrip("/")
    )
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "medgemma-4b-it"))
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", "local-no-key"))
    llm_timeout_seconds: float = field(default_factory=lambda: _env_float("LLM_TIMEOUT_SECONDS", 120.0))
    llm_temperature: float = field(default_factory=lambda: _env_float("LLM_TEMPERATURE", 0.0))
    llm_max_tokens: int = field(default_factory=lambda: _env_int("LLM_MAX_TOKENS", 2048))
    # Guardrail: refuse any base URL that is not a loopback / private LAN host.
    allow_remote_llm: bool = field(default_factory=lambda: _env_bool("ALLOW_REMOTE_LLM", False))

    # --- Local ASR (PhoWhisper via faster-whisper/CTranslate2) ----------------
    # "local" -> PhoWhisper CTranslate2 model; "mock" -> canned sample dialogue
    asr_mode: str = field(default_factory=lambda: os.getenv("ASR_MODE", "local").strip().lower())
    phowhisper_model_dir: str = field(
        default_factory=lambda: os.getenv(
            "PHOWHISPER_MODEL_DIR",
            os.getenv("WHISPER_MODEL_DIR", "").strip(),
        ).strip()
    )
    asr_device: str = field(default_factory=lambda: os.getenv("ASR_DEVICE", os.getenv("WHISPER_DEVICE", "cpu")))
    asr_compute_type: str = field(default_factory=lambda: os.getenv("ASR_COMPUTE_TYPE", os.getenv("WHISPER_COMPUTE_TYPE", "int8")))
    asr_language: str = field(default_factory=lambda: os.getenv("ASR_LANGUAGE", os.getenv("WHISPER_LANGUAGE", "vi")))
    asr_beam_size: int = field(default_factory=lambda: _env_int("ASR_BEAM_SIZE", _env_int("WHISPER_BEAM_SIZE", 5)))
    asr_initial_prompt: str = field(default_factory=lambda: os.getenv("ASR_INITIAL_PROMPT", "").strip())
    asr_pause_threshold: float = field(default_factory=lambda: _env_float("ASR_PAUSE_THRESHOLD", 0.8))
    max_audio_mb: int = field(default_factory=lambda: _env_int("MAX_AUDIO_MB", 100))

    # --- Speaker embeddings and conversation-level role classification ------
    asr_diarization_enabled: bool = field(default_factory=lambda: _env_bool("ASR_DIARIZATION_ENABLED", True))
    asr_speaker_model_path: str = field(default_factory=lambda: os.getenv("ASR_SPEAKER_MODEL_PATH", "").strip())
    asr_speaker_distance: float = field(default_factory=lambda: _env_float("ASR_SPEAKER_DISTANCE", 0.35))
    role_llm_enabled: bool = field(default_factory=lambda: _env_bool("ROLE_LLM_ENABLED", True))
    role_llm_base_url: str = field(default_factory=lambda: os.getenv("ROLE_LLM_BASE_URL", "").strip())
    role_llm_model: str = field(default_factory=lambda: os.getenv("ROLE_LLM_MODEL", "").strip())
    role_llm_api_key: str = field(default_factory=lambda: os.getenv("ROLE_LLM_API_KEY", "").strip())
    role_llm_timeout_seconds: float = field(default_factory=lambda: _env_float("ROLE_LLM_TIMEOUT_SECONDS", 15.0))
    role_llm_max_tokens: int = field(default_factory=lambda: _env_int("ROLE_LLM_MAX_TOKENS", 1024))

    # --- Audit trail --------------------------------------------------------
    min_critical_justification_len: int = field(
        default_factory=lambda: _env_int("MIN_CRITICAL_JUSTIFICATION_LEN", 15)
    )
    fast_dismissal_ms: int = field(default_factory=lambda: _env_int("FAST_DISMISSAL_MS", 500))
    genesis_hash: str = "0" * 64
    audit_lock_key: int = 0x434C494E  # pg advisory lock key ("CLIN")

    # --- Knowledge access ---------------------------------------------------
    # Primary source is PostgreSQL schema `knowledge`. When the DB is not
    # reachable (e.g. first-run demo on a laptop) the API may fall back to the
    # in-memory seed dataset, unless this flag is disabled.
    allow_seed_fallback: bool = field(default_factory=lambda: _env_bool("ALLOW_SEED_FALLBACK", True))


settings = Settings()

# Convenience aliases used across modules.
GENESIS_HASH = settings.genesis_hash
