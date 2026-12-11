from django_filters import rest_framework as filters
from rest_framework import permissions, viewsets

from .models import Payment, User
from .permissions import IsSelf
from .serializers import (
    PaymentSerializer,
    UserCreateSerializer,
    UserPublicSerializer,
    UserSerializer,
    UserUpdateSerializer,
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
    """CRUD платежей с фильтрацией и сортировкой по дате."""

    queryset = Payment.objects.select_related("user", "course", "lesson").all()
    serializer_class = PaymentSerializer
    filterset_class = PaymentFilter
    ordering_fields = ("payment_date", "amount")
    ordering = ("-payment_date",)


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
