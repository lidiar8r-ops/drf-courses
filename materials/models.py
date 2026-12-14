from django.conf import settings
from django.db import models


class Course(models.Model):
    """Курс — учебная программа, состоящая из уроков."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_courses",
        null=True,
        blank=True,
        verbose_name="Владелец",
    )
    title = models.CharField(max_length=200, verbose_name="Название")
    preview = models.ImageField(
        upload_to="courses/previews/",
        null=True,
        blank=True,
        verbose_name="Превью",
    )
    description = models.TextField(blank=True, verbose_name="Описание")
    # Время последнего обновления курса: используется, чтобы не рассылать
    # письма подписчикам чаще, чем раз в 4 часа.
    updated_at = models.DateTimeField(
        auto_now=True, verbose_name="Обновлён"
    )

    class Meta:
        verbose_name = "Курс"
        verbose_name_plural = "Курсы"

    def __str__(self):
        return self.title


class Lesson(models.Model):
    """Урок — часть курса."""

    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name="lessons",
        verbose_name="Курс",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_lessons",
        null=True,
        blank=True,
        verbose_name="Владелец",
    )
    title = models.CharField(max_length=200, verbose_name="Название")
    description = models.TextField(blank=True, verbose_name="Описание")
    preview = models.ImageField(
        upload_to="lessons/previews/",
        null=True,
        blank=True,
        verbose_name="Превью",
    )
    video_link = models.URLField(blank=True, verbose_name="Ссылка на видео")

    class Meta:
        verbose_name = "Урок"
        verbose_name_plural = "Уроки"

    def __str__(self):
        return self.title


class Subscription(models.Model):
    """Подписка пользователя на обновления курса."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscriptions",
        verbose_name="Пользователь",
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name="subscriptions",
        verbose_name="Курс",
    )

    class Meta:
        verbose_name = "Подписка"
        verbose_name_plural = "Подписки"
        constraints = (
            # Одна подписка на пару «пользователь — курс»
            models.UniqueConstraint(
                fields=("user", "course"),
                name="unique_user_course_subscription",
            ),
        )

    def __str__(self):
        return f"{self.user} — {self.course}"
