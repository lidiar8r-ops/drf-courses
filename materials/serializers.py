from rest_framework import serializers

from .models import Course, Lesson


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
        # Владелец назначается автоматически из request.user
        read_only_fields = ("owner",)


class CourseSerializer(serializers.ModelSerializer):
    """Курс вместе с уроками и их количеством."""

    lessons_count = serializers.SerializerMethodField()
    lessons = LessonSerializer(many=True, read_only=True)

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
        )
        read_only_fields = ("owner",)

    def get_lessons_count(self, obj):
        # len() работает с уже загруженным prefetch-кэшем,
        # без отдельного COUNT-запроса на каждый курс.
        return len(obj.lessons.all())
