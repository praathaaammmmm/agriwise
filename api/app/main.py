"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import FastAPI

from app.config import Settings
from app.providers.demo.adapter import DemoAdapter
from app.providers.llm.local import LocalLLMClient
from app.providers.snapshot.adapter import SnapshotAdapter
from app.providers.tts.local import LocalTTSClient
from app.providers.speech.local.client import LocalSpeechClient
from app.providers.speech.local.qwen_client import QwenSpeechClient
from app.providers.speech.local.stub import StubSpeechAdapter
from app.routes import answers, consents, farm, health, sessions, speech, villages
from app.storage.session_store import SessionStore

PURGE_INTERVAL_SECONDS = 60


def create_app(settings: Settings, store: SessionStore | None = None,
               run_purge_loop: bool = True) -> FastAPI:
    store = store or SessionStore()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        task = asyncio.create_task(_purge_loop(store)) if run_purge_loop else None
        try:
            yield
        finally:
            if task:
                task.cancel()

    app = FastAPI(title="AgriWise API", lifespan=lifespan)
    app.state.settings = settings
    app.state.store = store
    # Stage 1: simulated stub. Stage 2: the internal local speech service (speech-to-text only).
    # "qwen": Qwen3-ASR is the sole engine; no Whisper client is created, so Whisper is never called.
    if settings.speech_engine == "qwen":
        app.state.speech_adapter = QwenSpeechClient(settings.qwen_url)
    elif settings.speech_engine == "local":
        app.state.speech_adapter = LocalSpeechClient(settings.speech_url)  # Whisper, kept for rollback
    else:
        app.state.speech_adapter = StubSpeechAdapter()
    # TEMPORARY development-only Whisper vs Qwen comparison; off unless SPEECH_COMPARE=1.
    app.state.qwen_client = QwenSpeechClient(settings.qwen_url) if settings.speech_compare else None

    # Optional local LLM and local TTS (PLAN.md 5e). Internal network only; None means not used.
    app.state.llm_client = LocalLLMClient(settings.llm_url) if settings.llm_url else None
    app.state.tts_client = LocalTTSClient(settings.tts_url) if settings.tts_url else None

    if settings.data_mode == "demo":
        # The demo adapter is constructed only in demo mode.
        app.state.demo_adapter = DemoAdapter()
        app.state.village_adapter = app.state.demo_adapter
        app.state.satellite_provider_id = DemoAdapter.provider_id
    else:
        # Real-data mode only starts with an approved provider (see config.py) and a valid
        # operator snapshot; a missing or invalid snapshot stops startup (no fallback to demo).
        app.state.snapshot_adapter = SnapshotAdapter(settings.snapshot_path)
        app.state.village_adapter = app.state.snapshot_adapter
        app.state.satellite_provider_id = settings.satellite_provider
        # Live mandi prices (official data.gov.in / Agmarknet), real-data mode only; None without a key.
        from app.providers.market.datagov import from_env as market_from_env
        app.state.market_client = market_from_env()
        # Live area forecast (Open-Meteo, free, no key); real-data mode only.
        # Off unless the operator confirms Open-Meteo's terms apply (FORECAST_PROVIDER=open_meteo).
        import os
        from app.providers.forecast.openmeteo import OpenMeteoForecast
        app.state.forecast_client = OpenMeteoForecast() if os.environ.get("FORECAST_PROVIDER") == "open_meteo" else None
        if app.state.market_client is not None and run_purge_loop:
            # Warm the cache in the background so the first price question does not wait.
            import threading
            threading.Thread(target=_warm_market, args=(app.state.market_client,), daemon=True).start()

    for module in (health, sessions, consents, villages, answers, speech, farm):
        app.include_router(module.router)
    return app


def _warm_market(client) -> None:
    try:
        client.latest()
    except Exception:  # noqa: BLE001 - a later request reports the failure plainly
        pass


async def _purge_loop(store: SessionStore) -> None:
    while True:
        store.purge_expired()
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)
