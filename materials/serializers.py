from rest_framework import serializers

from .models import Course, Lesson
from .validators import validate_youtube_link


class LessonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lesson
        fields = (
            "id",
            "course",
            "owner",
            "title",
            "description",
            "preview",
            "video_link",
        )
        # Владелец назначается автоматически из request.user;
        # ссылка на видео допускается только на YouTube.
        read_only_fields = ("owner",)
        extra_kwargs = {
            "video_link": {"validators": [validate_youtube_link]},
        }


class SubscriptionResponseSerializer(serializers.Serializer):
    """Ответ переключения подписки на курс."""

    message = serializers.CharField(help_text="подписка добавлена/удалена")
    is_subscribed = serializers.BooleanField(
        help_text="True — подписка теперь есть, False — снята."
    )


class CourseSerializer(serializers.ModelSerializer):
    """Курс вместе с уроками и их количеством."""

    lessons_count = serializers.SerializerMethodField()
    lessons = LessonSerializer(many=True, read_only=True)
    is_subscribed = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = (
            "id",
            "owner",
            "title",
            "preview",
            "description",
            "lessons_count",
            "lessons",
            "is_subscribed",
        )
        read_only_fields = ("owner",)

    def get_lessons_count(self, obj) -> int:
        # len() работает с уже загруженным prefetch-кэшем,
        # без отдельного COUNT-запроса на каждый курс.
        return len(obj.lessons.all())

    def get_is_subscribed(self, obj) -> bool:
        # В списке признак приходит аннотацией из queryset,
        # при создании объекта — отдельным запросом.
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        annotated = getattr(obj, "is_subscribed", None)
        if annotated is not None:
            return annotated
        return obj.subscriptions.filter(user=user).exists()
