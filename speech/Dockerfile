# AgriWise local speech service (speech-to-text only).
# Building this image downloads Python packages: needs separate approval (A3).
# The Whisper model is NOT downloaded here; it is mounted read-only from ./models.
FROM python:3.12-slim

ENV HF_HUB_OFFLINE=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STT_MODEL_DIR=/models/faster-whisper-small \
    STT_DEVICE=cpu \
    STT_COMPUTE_TYPE=int8

WORKDIR /srv
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py ./

EXPOSE 9000
CMD ["python", "server.py"]
