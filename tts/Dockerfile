# AgriWise local Piper TTS (PLAN.md 5e). LOCAL USE ONLY: piper-tts is GPL-3.0-or-later and
# bundles eSpeak NG (GPL-3.0+). Do not publish or push this image. Voices are mounted read-only.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN pip install --no-cache-dir piper-tts==1.8.0
COPY server.py ./
EXPOSE 9002
CMD ["python", "server.py"]
