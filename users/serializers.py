from rest_framework import serializers

from .models import Payment, User


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = (
            "id",
            "user",
            "payment_date",
            "course",
            "lesson",
            "amount",
            "payment_method",
        )

    def validate(self, attrs):
        course = attrs.get("course", getattr(self.instance, "course", None))
        lesson = attrs.get("lesson", getattr(self.instance, "lesson", None))
        if (course is None) == (lesson is None):
            raise serializers.ValidationError(
                "Платёж должен относиться ровно к одному объекту: курсу или уроку."
            )
        return attrs


class PaymentHistorySerializer(serializers.ModelSerializer):
    """Краткая запись платежа для вложения в профиль пользователя."""

    course_title = serializers.SerializerMethodField()
    lesson_title = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = (
            "id",
            "payment_date",
            "amount",
            "payment_method",
            "course",
            "course_title",
            "lesson",
            "lesson_title",
        )

    def get_course_title(self, obj):
        return obj.course.title if obj.course else None

    def get_lesson_title(self, obj):
        return obj.lesson.title if obj.lesson else None


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)
    payments = PaymentHistorySerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "phone",
            "city",
            "avatar",
            "password",
            "payments",
        )

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        user = super().update(instance, validated_data)
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
        return user
