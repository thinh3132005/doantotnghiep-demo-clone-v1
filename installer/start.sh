#!/bin/sh
set -eu
case "$SERVICE" in
  warehouse)
    python manage.py migrate --noinput
    if [ ! -f /data/.ready ]; then
      python serve.py
      touch /data/.ready
    fi
    exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 120 ;;
  bi) exec uvicorn serve:app --host 0.0.0.0 --port 8000 ;;
  pos) exec uvicorn app.main:app --host 0.0.0.0 --port 8000 ;;
  *) exit 2 ;;
esac
