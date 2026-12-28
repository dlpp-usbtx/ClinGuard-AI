"""Central configuration for ClinGuard AI (offline / on-premise only).

Every value can be overridden through environment variables so the same code
runs on a doctor's desktop, in the on-premise LAN compose stack, and in tests.
No setting in this module ever points to a third-party cloud service.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlsplit

logger = logging.getLogger("clinguard.config")
_REPO_ROOT = Path(__file__).resolve().parents[1]
_RUNTIME_LOCK = threading.RLock()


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
    # Ignored local file for persisting runtime LLM URL updates across restarts.
    llm_runtime_config_path: str = field(
        default_factory=lambda: os.getenv(
            "LLM_RUNTIME_CONFIG_PATH",
            str(_REPO_ROOT / "work" / "llm_runtime.json"),
        ).strip()
    )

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


def normalize_llm_base_url(raw_url: str) -> str:
    """Validate and normalize an OpenAI-compatible LLM base URL ending with ``/v1``."""
    if not isinstance(raw_url, str):
        raise ValueError("URL LLM phải là chuỗi hợp lệ.")
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("URL LLM không được để trống.")
    if any(ch.isspace() for ch in cleaned):
        raise ValueError("URL LLM không được chứa khoảng trắng.")

    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("URL LLM phải bắt đầu bằng http:// hoặc https://.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URL LLM không được chứa thông tin đăng nhập.")
    if not parsed.hostname:
        raise ValueError("URL LLM thiếu tên miền hoặc địa chỉ máy chủ hợp lệ.")
    if parsed.query or parsed.fragment:
        raise ValueError("URL LLM không được chứa query string (?) hoặc fragment (#).")

    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Cổng (port) trong URL LLM không hợp lệ.") from exc

    host = parsed.hostname.lower()
    if ":" in host and not host.startswith("["):
        netloc = f"[{host}]"
    else:
        netloc = host
    if port is not None:
        netloc = f"{netloc}:{port}"

    path = (parsed.path or "").rstrip("/")
    for suffix in ("/chat/completions", "/models"):
        if path.lower().endswith(suffix):
            path = path[: -len(suffix)].rstrip("/")
            break
    if not path.lower().endswith("/v1"):
        path = f"{path}/v1" if path else "/v1"

    return f"{scheme}://{netloc}{path}"


def _resolve_runtime_config_path(
    current_settings: Optional[Settings] = None,
    config_path: Optional[Path] = None,
) -> Path:
    if config_path is not None:
        return Path(config_path)
    active = current_settings or settings
    raw_path = (active.llm_runtime_config_path or "").strip()
    if raw_path:
        return Path(raw_path)
    return _REPO_ROOT / "work" / "llm_runtime.json"


def get_default_llm_base_url(current_settings: Optional[Settings] = None) -> str:
    """Return the normalized ``LLM_BASE_URL`` from ``.env`` / environment."""
    active = current_settings or settings
    raw = (active.llm_base_url or "").strip()
    try:
        return normalize_llm_base_url(raw)
    except ValueError:
        return raw.rstrip("/")


def read_runtime_llm_config(
    current_settings: Optional[Settings] = None,
    config_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Read runtime LLM URL override from disk; returns ``None`` if absent or invalid."""
    path = _resolve_runtime_config_path(current_settings=current_settings, config_path=config_path)
    with _RUNTIME_LOCK:
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning("Không đọc được file cấu hình LLM runtime (%s); dùng mặc định .env.", exc.__class__.__name__)
            return None
    if not isinstance(payload, dict):
        return None
    raw_url = payload.get("llm_base_url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        return None
    try:
        normalized = normalize_llm_base_url(raw_url)
    except ValueError:
        logger.warning("URL trong file cấu hình LLM runtime không hợp lệ; dùng mặc định .env.")
        return None
    return {
        "llm_base_url": normalized,
        "updated_at": payload.get("updated_at"),
        "updated_by": payload.get("updated_by"),
    }


def get_active_llm_base_url(
    current_settings: Optional[Settings] = None,
    config_path: Optional[Path] = None,
) -> str:
    """Resolve the active LLM base URL: runtime override first, fallback to ``.env``."""
    active = current_settings or settings
    # If caller passed a test-overridden Settings with a custom llm_base_url, respect it.
    if current_settings is not None and current_settings.llm_base_url != settings.llm_base_url:
        return get_default_llm_base_url(current_settings)
    runtime = read_runtime_llm_config(current_settings=active, config_path=config_path)
    if runtime is not None:
        return runtime["llm_base_url"]
    return get_default_llm_base_url(active)


def get_llm_base_url_source(
    current_settings: Optional[Settings] = None,
    config_path: Optional[Path] = None,
) -> str:
    """Return ``'runtime'`` when using the local override file, otherwise ``'env'``."""
    active = current_settings or settings
    if current_settings is not None and current_settings.llm_base_url != settings.llm_base_url:
        return "env"
    runtime = read_runtime_llm_config(current_settings=active, config_path=config_path)
    return "runtime" if runtime is not None else "env"


def set_runtime_llm_base_url(
    raw_url: str,
    *,
    updated_by: Optional[str] = None,
    current_settings: Optional[Settings] = None,
    config_path: Optional[Path] = None,
) -> str:
    """Validate, normalize, and persist the runtime LLM base URL atomically."""
    normalized = normalize_llm_base_url(raw_url)
    path = _resolve_runtime_config_path(current_settings=current_settings, config_path=config_path)
    payload = {
        "llm_base_url": normalized,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": (updated_by or "").strip() or None,
    }
    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    with _RUNTIME_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".llm_runtime_", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(serialized)
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    return normalized


def reset_runtime_llm_base_url(
    *,
    current_settings: Optional[Settings] = None,
    config_path: Optional[Path] = None,
) -> str:
    """Delete the runtime LLM override file and return the ``.env`` default URL."""
    path = _resolve_runtime_config_path(current_settings=current_settings, config_path=config_path)
    with _RUNTIME_LOCK:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    return get_default_llm_base_url(current_settings)
