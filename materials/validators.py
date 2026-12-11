"""Валидаторы полей материалов."""

from urllib.parse import urlparse

from rest_framework.serializers import ValidationError

# Допустимые домены YouTube: основной и короткие ссылки youtu.be
YOUTUBE_HOSTS = ("youtube.com", "youtu.be")


def validate_youtube_link(value):
    """Разрешает ссылки только на видеохостинг YouTube.

    Допустимы youtube.com и его поддомены (www., m.), а также короткие
    ссылки youtu.be. Пустое значение пропускается: video_link необязателен.
    """
    if not value:
        return value

    host = (urlparse(value).hostname or "").lower()
    is_youtube = any(
        host == allowed or host.endswith(f".{allowed}")
        for allowed in YOUTUBE_HOSTS
    )
    if not is_youtube:
        raise ValidationError(
            "Ссылка на видео должна вести на YouTube "
            "(youtube.com или youtu.be)."
        )
    return value
