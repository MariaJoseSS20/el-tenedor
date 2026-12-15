#!/usr/bin/env bash
# Script de arranque en Render (free tier).
set -o errexit

# CSS/JS del admin y demás estáticos (WhiteNoise los sirve desde STATIC_ROOT).
python manage.py collectstatic --no-input

python manage.py migrate --no-input
# Solo carga el catálogo inicial en una base vacía; nunca pisa cambios de la dueña.
python manage.py seed_menu --if-empty
exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:${PORT:-8000} \
  --workers 1 \
  --threads 4 \
  --timeout 60
