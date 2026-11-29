# speech (Stage 2: speech-to-text only; code written, not yet built or run)

Local speech-to-text for Hindi, English and mixed speech, running on the AgriWise PC (PLAN.md section 5b).

- Engine: faster-whisper with the Whisper **small** model, CPU, int8.
- `server.py`: `POST /transcribe?language=auto|hi|en` (raw audio body), `GET /health`.
- No internet at runtime: the service sits only on the internal `speech_internal` Compose network.
- The model is loaded from `/models/faster-whisper-small` (mounted read-only from `models/`, which is gitignored). The service never downloads it. Model weights are never committed.
- Audio and text are processed in memory only. Nothing is stored or logged.
- Text-to-speech is **not** included until local Hindi and English voices clear their licence review.

Before it can run (each needs approval):
1. Build the image (downloads `faster-whisper` and its dependencies).
2. Place the CTranslate2 Whisper small model in `models/faster-whisper-small/`.
3. Start the API with `SPEECH_ENGINE=local` and start this service (Compose `speech` profile).
