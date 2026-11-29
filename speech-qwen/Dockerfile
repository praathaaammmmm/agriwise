# TEMPORARY local comparison service (Qwen3-ASR-0.6B-hf). Not for publication or redistribution.
# Built FROM the locally built base image agriwise-speech-qwen:local-test (CPU PyTorch 2.15.0+cpu,
# transformers 5.24.1; no PyAV/FFmpeg, kernels or accelerate). Building this needs no download.
# The model is mounted read-only from ./models/qwen3-asr-0.6b-hf; it is never downloaded at runtime.
FROM agriwise-speech-qwen:local-test

ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    USE_HUB_KERNELS=0 \
    PYTHONDONTWRITEBYTECODE=1 \
    QWEN_MODEL_DIR=/models/qwen3-asr-0.6b-hf \
    SPEECH_PORT=9001

WORKDIR /srv
COPY server.py ./
EXPOSE 9001
CMD ["python", "server.py"]
