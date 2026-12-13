from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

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
            "stripe_product_id",
            "stripe_price_id",
            "stripe_session_id",
            "payment_link",
            "status",
        )
        # Данные Stripe заполняются только действиями pay/status
        read_only_fields = (
            "stripe_product_id",
            "stripe_price_id",
            "stripe_session_id",
            "payment_link",
            "status",
        )

    def validate(self, attrs):
        course = attrs.get("course", getattr(self.instance, "course", None))
        lesson = attrs.get("lesson", getattr(self.instance, "lesson", None))
        if (course is None) == (lesson is None):
            raise serializers.ValidationError(
                "Платёж должен относиться ровно к одному объекту: курсу или уроку."
            )
        return attrs


class PaymentStatusSerializer(serializers.Serializer):
    """Ответ проверки статуса оплаты по данным Stripe."""

    payment = PaymentSerializer()
    stripe_status = serializers.CharField(
        help_text="Статус сессии в Stripe: open, complete, expired."
    )
    payment_status = serializers.CharField(
        help_text="Статус платежа в Stripe: paid, unpaid, no_payment_required."
    )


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

    def get_course_title(self, obj) -> str | None:
        return obj.course.title if obj.course else None

    def get_lesson_title(self, obj) -> str | None:
        return obj.lesson.title if obj.lesson else None


class UserSerializer(serializers.ModelSerializer):
    """Полный профиль: только для просмотра своего профиля."""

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
            "payments",
        )
        read_only_fields = fields


class UserPublicSerializer(serializers.ModelSerializer):
    """Общая информация о пользователе для чужих профилей.

    Без фамилии, пароля и истории платежей.
    """

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "phone",
            "city",
            "avatar",
        )


class UserCreateSerializer(serializers.ModelSerializer):
    """Регистрация пользователя: POST /api/users/."""

    email = serializers.EmailField(
        validators=[
            UniqueValidator(
                queryset=User.objects.all(),
                message="Пользователь с таким email уже зарегистрирован.",
            )
        ]
    )
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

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
        )

    def validate_email(self, value):
        email = User.objects.normalize_email(value)
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                "Пользователь с таким email уже зарегистрирован."
            )
        return email

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class UserUpdateSerializer(serializers.ModelSerializer):
    """Редактирование своего профиля; пароль меняется только по желанию."""

    password = serializers.CharField(
        write_only=True,
        required=False,
        style={"input_type": "password"},
    )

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
        )
        read_only_fields = ("id",)

    def validate_password(self, value):
        validate_password(value)
        return value

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        user = super().update(instance, validated_data)
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
        return user
