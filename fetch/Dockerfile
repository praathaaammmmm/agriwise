# Operator-only snapshot fetch (PLAN.md 5e). Not part of the running app; never started by Compose.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR \
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=.tif \
    GDAL_HTTP_USERAGENT=agriwise-operator-fetch/1
WORKDIR /fetch
# rasterio's bundled GDAL needs the system expat library (MIT licence).
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY fetch_snapshot.py ./
COPY tests ./tests
ENTRYPOINT ["python", "fetch_snapshot.py"]
