from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import PaymentViewSet, UserRetrieveUpdateAPIView

router = DefaultRouter()
router.register(r"payments", PaymentViewSet, basename="payment")

urlpatterns = [
    path(
        "users/<int:pk>/",
        UserRetrieveUpdateAPIView.as_view(),
        name="user-detail",
    ),
] + router.urls
