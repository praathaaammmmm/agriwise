FROM python:3.12-slim

WORKDIR /srv
COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir ".[test]"
COPY fixtures ./fixtures
COPY tests ./tests

EXPOSE 8000
# Validates DATA_MODE and settings, then starts the server. Exits non-zero on invalid config.
CMD ["python", "-m", "app"]
