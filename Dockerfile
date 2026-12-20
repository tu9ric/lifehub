FROM python:3.13-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DEBUG=0
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY . .
RUN python scripts/build_assets.py
RUN SECRET_KEY=build-only-not-a-runtime-key python manage.py collectstatic --noinput
RUN useradd -u 10001 -m orbit && mkdir -p /app/media /app/backups /app/state && chown -R orbit:orbit /app
USER orbit
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "120"]
