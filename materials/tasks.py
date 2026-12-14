"""Celery-задачи приложения materials."""

import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

from .models import Course

logger = logging.getLogger(__name__)


@shared_task
def send_course_update_email(course_id: int) -> int:
    """Рассылает подписчикам курса письмо об обновлении материалов.

    Задача вызывается из контроллера обновления курса (или урока) после
    успешного сохранения. Возвращает количество отправленных писем.
    """
    try:
        course = Course.objects.prefetch_related("subscriptions__user").get(
            pk=course_id
        )
    except Course.DoesNotExist:
        logger.warning("Курс %s не найден — рассылка пропущена", course_id)
        return 0

    # Активные подписчики с заполненным email
    emails = [
        subscription.user.email
        for subscription in course.subscriptions.all()
        if subscription.user.email and subscription.user.is_active
    ]
    if not emails:
        return 0

    subject = f"Курс «{course.title}» обновлён"
    message = (
        f"Здравствуйте!\n\n"
        f"В курсе «{course.title}» появились обновления материалов.\n"
        f"Заходите посмотреть новые уроки.\n\n"
        f"— Учебная платформа LMS"
    )
    # Каждому подписчику — отдельное письмо, без раскрытия чужих адресов
    for email in emails:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
    logger.info("Курс %s: отправлено писем — %s", course_id, len(emails))
    return len(emails)
