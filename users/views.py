from django.http import HttpResponse
from django_filters import rest_framework as filters
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Payment, User
from .permissions import IsSelf
from .serializers import (
    PaymentSerializer,
    PaymentStatusSerializer,
    UserCreateSerializer,
    UserPublicSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from .services.stripe_service import (
    StripeServiceError,
    create_checkout_session,
    create_price,
    create_product,
    retrieve_session,
    session_status_to_payment_status,
)


class PaymentFilter(filters.FilterSet):
    """Фильтры платежей по курсу, уроку и способу оплаты."""

    class Meta:
        model = Payment
        fields = {
            "course": ["exact"],
            "lesson": ["exact"],
            "payment_method": ["exact"],
        }


class PaymentViewSet(viewsets.ModelViewSet):
    """CRUD платежей с фильтрацией и сортировкой по дате.

    Дополнительно: создание оплаты в Stripe (pay) и проверка её статуса
    (status). Оба действия доступны только владельцу платежа.
    """

    queryset = Payment.objects.select_related("user", "course", "lesson").all()
    serializer_class = PaymentSerializer
    filterset_class = PaymentFilter
    ordering_fields = ("payment_date", "amount")
    ordering = ("-payment_date",)

    def _check_owner(self, request, payment):
        """Владелец платежа — сам пользователь или суперпользователь."""
        if payment.user_id != request.user.pk and not request.user.is_superuser:
            return Response(
                {"detail": "Оплатить можно только собственный платёж."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return None

    @extend_schema(
        summary="Создать оплату через Stripe",
        description=(
            "Создаёт в Stripe продукт, цену (сумма платежа в копейках) "
            "и сессию оплаты. Сохраняет id продукта, цены и сессии, "
            "ссылку на оплату и статус в модели платежа. "
            "Ссылка возвращается в поле payment_link."
        ),
        request=None,
        responses={
            200: PaymentSerializer,
            400: OpenApiResponse(
                description="Платёж не за курс или Stripe не настроен."
            ),
            403: OpenApiResponse(description="Чужой платёж."),
            404: OpenApiResponse(description="Платёж не найден."),
            502: OpenApiResponse(description="Ошибка Stripe."),
        },
    )
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        payment = self.get_object()
        error = self._check_owner(request, payment)
        if error is not None:
            return error
        if payment.course is None:
            return Response(
                {
                    "detail": (
                        "Оплата через Stripe доступна только для платежей "
                        "за курс."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Ссылка уже создана — повторно не ходим в Stripe
        if payment.payment_link:
            return Response(self.get_serializer(payment).data)

        course = payment.course
        try:
            product = create_product(
                name=course.title, description=course.description
            )
            price = create_price(product_id=product.id, amount=payment.amount)
            session = create_checkout_session(
                price_id=price.id, payment_id=payment.pk
            )
        except StripeServiceError as exc:
            return Response(
                {"detail": f"Ошибка Stripe: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        payment.stripe_product_id = product.id
        payment.stripe_price_id = price.id
        payment.stripe_session_id = session.id
        payment.payment_link = session.url
        payment.status = Payment.Status.PENDING
        payment.save(
            update_fields=(
                "stripe_product_id",
                "stripe_price_id",
                "stripe_session_id",
                "payment_link",
                "status",
            )
        )
        return Response(self.get_serializer(payment).data)

    @extend_schema(
        summary="Проверить статус оплаты",
        description=(
            "Запрашивает сессию оплаты в Stripe по сохранённому "
            "stripe_session_id, обновляет статус платежа в модели."
        ),
        responses={
            200: PaymentStatusSerializer,
            400: OpenApiResponse(description="Оплата ещё не создана."),
            403: OpenApiResponse(description="Чужой платёж."),
            404: OpenApiResponse(description="Платёж не найден."),
            502: OpenApiResponse(description="Ошибка Stripe."),
        },
    )
    @action(detail=True, methods=["get"], url_path="status")
    def session_status(self, request, pk=None):
        payment = self.get_object()
        error = self._check_owner(request, payment)
        if error is not None:
            return error
        if not payment.stripe_session_id:
            return Response(
                {"detail": "Оплата ещё не создана: вызовите POST .../pay/."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            session = retrieve_session(payment.stripe_session_id)
        except StripeServiceError as exc:
            return Response(
                {"detail": f"Ошибка Stripe: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        payment.status = session_status_to_payment_status(session)
        payment.save(update_fields=("status",))
        data = {
            "payment": PaymentSerializer(payment).data,
            "stripe_status": session.status,
            "payment_status": session.payment_status,
        }
        return Response(data)


class PaymentSuccessPage(APIView):
    """Простая страница, куда Stripe возвращает после успешной оплаты."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request):
        return HttpResponse(
            "<h1>Оплата прошла успешно</h1>"
            "<p>Спасибо! Доступ к курсу открыт.</p>",
            content_type="text/html; charset=utf-8",
        )


class PaymentCancelPage(APIView):
    """Простая страница, куда Stripe возвращает при отмене оплаты."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request):
        return HttpResponse(
            "<h1>Оплата отменена</h1>"
            "<p>Вы можете вернуться и оплатить курс ещё раз.</p>",
            content_type="text/html; charset=utf-8",
        )


class UserViewSet(viewsets.ModelViewSet):
    """CRUD пользователей; create — регистрация.

    Регистрация открыта без авторизации. Свой профиль виден полностью,
    чужой — только общая информация (без фамилии, пароля и платежей).
    Редактировать и удалять можно только свой профиль.
    """

    queryset = User.objects.prefetch_related("payments").all()

    def get_serializer_class(self):
        if self.action == "create":
            return UserCreateSerializer
        if self.action in ("update", "partial_update"):
            return UserUpdateSerializer
        if self.action == "retrieve":
            # При генерации схемы нет pk и объекта — показываем полный профиль
            if getattr(self, "swagger_fake_view", False):
                return UserSerializer
            if self.get_object() == self.request.user:
                return UserSerializer
            return UserPublicSerializer
        return UserPublicSerializer  # list

    def get_permissions(self):
        if self.action == "create":
            self.permission_classes = [permissions.AllowAny]
        elif self.action in ("update", "partial_update", "destroy"):
            self.permission_classes = [permissions.IsAuthenticated & IsSelf]
        else:
            self.permission_classes = [permissions.IsAuthenticated]
        return super().get_permissions()
