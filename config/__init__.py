"""Загрузка Celery при старте Django.

Импорт гарантирует, что приложение Celery создаётся при любом запуске
проекта (manage.py, wsgi, celery worker/beat), и задачи из tasks.py
всех приложений регистрируются.
"""

from .celery import app as celery_app

__all__ = ("celery_app",)
