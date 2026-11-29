"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import FastAPI

from app.config import Settings
from app.providers.demo.adapter import DemoAdapter
from app.providers.speech.local.client import LocalSpeechClient
from app.providers.speech.local.qwen_client import QwenSpeechClient
from app.providers.speech.local.stub import StubSpeechAdapter
from app.routes import answers, consents, health, sessions, speech, villages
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

    if settings.data_mode == "demo":
        # The demo adapter is constructed only in demo mode.
        app.state.demo_adapter = DemoAdapter()
        app.state.satellite_provider_id = DemoAdapter.provider_id
    else:
        # Real-data mode only starts with an approved provider (see config.py).
        app.state.satellite_provider_id = settings.satellite_provider

    for module in (health, sessions, consents, villages, answers, speech):
        app.include_router(module.router)
    return app


async def _purge_loop(store: SessionStore) -> None:
    while True:
        store.purge_expired()
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)
