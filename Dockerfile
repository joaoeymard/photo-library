FROM node:24-bookworm-slim AS frontend

WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PHOTO_LIBRARY_DATA=/data

RUN apt-get update \
    && apt-get install -y --no-install-recommends libimage-exiftool-perl \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o 1000 -g 1000 /data /photos

WORKDIR /data
COPY pyproject.toml LICENSE /opt/photo-library/
COPY photo_library/ /opt/photo-library/photo_library/
RUN python -m pip install --no-cache-dir '/opt/photo-library[heic]'
COPY --from=frontend /app/out/ /usr/local/lib/python3.12/site-packages/photo_library/frontend_export/

USER 1000:1000
CMD ["photo", "serve", "--host", "0.0.0.0"]
