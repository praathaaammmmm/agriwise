"""Startup configuration. Fails fast; never falls back to a default mode."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

VALID_MODES = ("real", "demo")

# The API makes no Google calls. This records the source of its read-only operator snapshot.
APPROVED_SATELLITE_PROVIDERS: frozenset[str] = frozenset({
    "google_earth_engine",
})
DEFAULT_SNAPSHOT_PATH = "/srv/data/snapshot.json"


class ConfigError(Exception):
    """Invalid configuration. The message names settings, never their values."""


VALID_SPEECH_ENGINES = ("stub", "local", "qwen")


@dataclass(frozen=True)
class Settings:
    data_mode: str
    satellite_provider: str | None
    # "stub": simulated speech (Stage 1). "local": the internal Whisper service (kept for rollback).
    # "qwen": the internal Qwen3-ASR service, the sole engine for the hackathon MVP (Whisper never called).
    speech_engine: str = "stub"
    speech_url: str = "http://speech:9000"
    # TEMPORARY development-only Whisper vs Qwen comparison. Off unless SPEECH_COMPARE=1.
    speech_compare: bool = False
    qwen_url: str = "http://speech-qwen:9001"
    # Real-data mode: the operator snapshot file (read-only).
    snapshot_path: str = DEFAULT_SNAPSHOT_PATH
    # Optional local LLM (llama.cpp) and local TTS (Piper). None means not used.
    llm_url: str | None = None
    tts_url: str | None = None


def _speech(env: Mapping[str, str]) -> tuple[str, str]:
    # Unset means the simulated stub: the safe choice, which records nothing.
    engine = env.get("SPEECH_ENGINE") or "stub"
    if engine not in VALID_SPEECH_ENGINES:
        raise ConfigError("SPEECH_ENGINE must be 'stub', 'local' or 'qwen'.")
    return engine, env.get("SPEECH_URL") or "http://speech:9000"


def _compare(env: Mapping[str, str], engine: str) -> tuple[bool, str]:
    flag = env.get("SPEECH_COMPARE") or "0"
    if flag not in ("0", "1"):
        raise ConfigError("SPEECH_COMPARE must be '0' or '1'.")
    if flag == "1" and engine != "local":
        raise ConfigError("SPEECH_COMPARE=1 requires SPEECH_ENGINE=local.")
    return flag == "1", env.get("QWEN_URL") or "http://speech-qwen:9001"


def _local_ai(env: Mapping[str, str]) -> dict:
    return {"llm_url": env.get("LLM_URL") or None, "tts_url": env.get("TTS_URL") or None}


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    engine, speech_url = _speech(env)
    compare, qwen_url = _compare(env, engine)
    ai = _local_ai(env)
    mode = env.get("DATA_MODE")
    if mode not in VALID_MODES:
        raise ConfigError(
            "DATA_MODE must be set to 'real' or 'demo'. "
            "Start with compose.demo.yaml or compose.real.yaml."
        )
    if mode == "demo":
        return Settings(data_mode="demo", satellite_provider=None,
                        speech_engine=engine, speech_url=speech_url,
                        speech_compare=compare, qwen_url=qwen_url, **ai)

    provider = env.get("SATELLITE_PROVIDER") or None
    if provider is None:
        raise ConfigError("Real-data mode requires SATELLITE_PROVIDER, which is not set.")
    if provider not in APPROVED_SATELLITE_PROVIDERS:
        raise ConfigError(
            "Real-data mode requires an approved satellite provider. "
            "SATELLITE_PROVIDER is not one of the approved providers (see PLAN.md)."
        )
    return Settings(data_mode="real", satellite_provider=provider,
                    speech_engine=engine, speech_url=speech_url,
                    speech_compare=compare, qwen_url=qwen_url,
                    snapshot_path=env.get("SNAPSHOT_PATH") or DEFAULT_SNAPSHOT_PATH, **ai)
