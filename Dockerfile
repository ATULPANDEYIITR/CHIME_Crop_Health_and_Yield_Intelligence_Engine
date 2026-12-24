FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CHIME_HOST=0.0.0.0 \
    CHIME_PORT=8080 \
    CHIME_DATABASE_PATH=/data/chime.sqlite3

WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && groupadd --system --gid 10001 chime \
    && useradd --system --uid 10001 --gid chime --home-dir /app chime \
    && mkdir -p /data \
    && chown -R chime:chime /data /app

COPY --chown=chime:chime chime ./chime
COPY --chown=chime:chime web ./web

USER chime
EXPOSE 8080
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/api/v1/health', timeout=2).read()" || exit 1

CMD ["waitress-serve", "--listen=0.0.0.0:8080", "--threads=8", "chime.app:application"]
