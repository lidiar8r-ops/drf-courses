"""Настройка приложения Celery для проекта config."""

import os

from celery import Celery

# Модуль настроек Django — celery-утилитам он нужен до запуска Django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")

# Все настройки Celery берём из settings.py по префиксу CELERY_
# (брокер, хранилище результатов, таймзона, расписание beat)
app.config_from_object("django.conf:settings", namespace="CELERY")

# Ищем tasks.py в каждом приложении из INSTALLED_APPS
app.autodiscover_tasks()
