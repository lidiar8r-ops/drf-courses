from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    CourseViewSet,
    LessonListCreateAPIView,
    LessonRetrieveUpdateDestroyAPIView,
    SubscriptionView,
)

router = DefaultRouter()
router.register(r"courses", CourseViewSet, basename="course")

urlpatterns = [
    path(
        "courses/<int:course_id>/subscribe/",
        SubscriptionView.as_view(),
        name="course-subscribe",
    ),
    path(
        "lessons/",
        LessonListCreateAPIView.as_view(),
        name="lesson-list",
    ),
    path(
        "lessons/<int:pk>/",
        LessonRetrieveUpdateDestroyAPIView.as_view(),
        name="lesson-detail",
    ),
] + router.urls
