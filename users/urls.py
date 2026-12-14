from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

from .views import (
    PaymentCancelPage,
    PaymentSuccessPage,
    PaymentViewSet,
    UserViewSet,
)

router = DefaultRouter()
router.register(r"users", UserViewSet, basename="user")
router.register(r"payments", PaymentViewSet, basename="payment")

urlpatterns = [
    # Открыты без авторизации
    path("token/", TokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    # Страницы возврата Stripe — до router.urls, чтобы "success"/"cancel"
    # не перехватывались маршрутом payments/{pk}/
    path(
        "payments/success/",
        PaymentSuccessPage.as_view(),
        name="payment-success",
    ),
    path(
        "payments/cancel/",
        PaymentCancelPage.as_view(),
        name="payment-cancel",
    ),
] + router.urls
