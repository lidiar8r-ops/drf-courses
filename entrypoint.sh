#!/bin/sh
# Стартовый скрипт контейнера приложения.
set -e

# Миграции и статика нужны только веб-приложению (Gunicorn).
# Celery worker и beat используют тот же образ, но базу не мигрируют:
# иначе три контейнера одновременно лезут в схему при старте.
if [ "$1" = "gunicorn" ]; then
    echo "Применяем миграции..."
    python manage.py migrate --noinput

    echo "Собираем статические файлы..."
    python manage.py collectstatic --noinput
fi

exec "$@"
