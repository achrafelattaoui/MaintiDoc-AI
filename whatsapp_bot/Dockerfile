# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN groupadd --gid 10001 maintidoc \
    && useradd --uid 10001 --gid 10001 --shell /bin/false --create-home maintidoc

COPY whatsapp_bot/requirements.txt ./whatsapp_bot/requirements.txt
RUN pip install --no-cache-dir --no-compile -r whatsapp_bot/requirements.txt

COPY --chown=maintidoc:maintidoc whatsapp_bot/ ./whatsapp_bot/

RUN mkdir -p /app/data && chown -R maintidoc:maintidoc /app/data

USER maintidoc

EXPOSE 8090

STOPSIGNAL SIGTERM

CMD ["python", "-m", "whatsapp_bot.main"]
