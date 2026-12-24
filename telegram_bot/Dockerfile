# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN groupadd --gid 10001 maintidoc \
    && useradd --uid 10001 --gid 10001 --shell /bin/false --create-home maintidoc

COPY telegram_bot/requirements.txt ./telegram_bot/requirements.txt
RUN pip install --no-cache-dir --no-compile -r telegram_bot/requirements.txt

COPY --chown=maintidoc:maintidoc telegram_bot/ ./telegram_bot/

USER maintidoc

STOPSIGNAL SIGTERM

CMD ["python", "-m", "telegram_bot.main"]
