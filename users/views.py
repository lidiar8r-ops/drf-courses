from django_filters import rest_framework as filters
from rest_framework import viewsets
from rest_framework.generics import RetrieveUpdateAPIView

from .models import Payment, User
from .serializers import PaymentSerializer, UserSerializer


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


class UserRetrieveUpdateAPIView(RetrieveUpdateAPIView):
    """Просмотр и редактирование профиля любого пользователя.

    Выбран Generic-класс: задаче нужна работа с одним объектом,
    поэтому полноценный Viewset дал бы лишние маршруты.
    """

    queryset = User.objects.prefetch_related("payments").all()
    serializer_class = UserSerializer
