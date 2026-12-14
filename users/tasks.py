"""Celery-задачи приложения users."""

import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .models import User

logger = logging.getLogger(__name__)


@shared_task
def block_inactive_users(days: int = 30) -> int:
    """Блокирует пользователей, не заходивших дольше `days` дней.

    Дата последнего входа берётся из поля last_login, сравнение — через
    timezone.now() в таймзоне проекта. Обновление выполняется одним
    запросом (батчем), без поштучных save().

    Возвращает количество заблокированных пользователей.
    """
    time_off = timezone.now() - timedelta(days=days)
    blocked = User.objects.filter(
        is_active=True,
        last_login__lt=time_off,
    ).update(is_active=False)
    logger.info(
        "Неактивные пользователи: порог %s, заблокировано %s",
        time_off,
        blocked,
    )
    return blocked
