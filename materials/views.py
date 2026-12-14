from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Course, Lesson, Subscription
from .paginators import CoursePagination, LessonPagination
from .permissions import MODERATOR_GROUP, IsModerator, IsOwner
from .serializers import (
    CourseSerializer,
    LessonSerializer,
    SubscriptionResponseSerializer,
)


class CourseViewSet(viewsets.ModelViewSet):
    """CRUD курсов. Модератор видит и правит все курсы, но не создаёт
    и не удаляет их; остальные пользователи работают только со своими."""

    serializer_class = CourseSerializer
    pagination_class = CoursePagination

    def get_queryset(self):
        # При генерации схемы (drf-spectacular) request.user анонимный
        if getattr(self, "swagger_fake_view", False):
            return Course.objects.none()
        queryset = Course.objects.select_related("owner").prefetch_related(
            "lessons"
        )
        # Признак подписки текущего пользователя — одним EXISTS-запросом
        # для всего списка, без запроса на каждый курс.
        queryset = queryset.annotate(
            is_subscribed=Exists(
                Subscription.objects.filter(
                    course=OuterRef("pk"), user=self.request.user
                )
            )
        )
        if self.request.user.groups.filter(name=MODERATOR_GROUP).exists():
            return queryset
        return queryset.filter(owner=self.request.user)

    def get_permissions(self):
        if self.action == "create":
            # Создавать курсы модератор не может
            self.permission_classes = [IsAuthenticated & ~IsModerator]
        elif self.action == "destroy":
            # Удалять может только владелец, и только если он не модератор
            self.permission_classes = [IsAuthenticated & IsOwner & ~IsModerator]
        else:
            # list, retrieve, update, partial_update
            self.permission_classes = [IsAuthenticated & (IsModerator | IsOwner)]
        return super().get_permissions()

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class LessonListCreateAPIView(generics.ListCreateAPIView):
    """Список уроков и создание нового урока."""

    serializer_class = LessonSerializer
    pagination_class = LessonPagination

    def get_queryset(self):
        # При генерации схемы (drf-spectacular) request.user анонимный
        if getattr(self, "swagger_fake_view", False):
            return Lesson.objects.none()
        queryset = Lesson.objects.select_related("course", "owner")
        if self.request.user.groups.filter(name=MODERATOR_GROUP).exists():
            return queryset
        return queryset.filter(owner=self.request.user)

    def get_permissions(self):
        if self.request.method == "POST":
            # Создавать уроки модератор не может
            return [(IsAuthenticated & ~IsModerator)()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class LessonRetrieveUpdateDestroyAPIView(
    generics.RetrieveUpdateDestroyAPIView
):
    """Получение, изменение и удаление одного урока."""

    serializer_class = LessonSerializer

    def get_queryset(self):
        # При генерации схемы (drf-spectacular) request.user анонимный
        if getattr(self, "swagger_fake_view", False):
            return Lesson.objects.none()
        queryset = Lesson.objects.select_related("course", "owner")
        if self.request.user.groups.filter(name=MODERATOR_GROUP).exists():
            return queryset
        return queryset.filter(owner=self.request.user)

    def get_permissions(self):
        if self.request.method == "DELETE":
            # Удалять может только владелец-немодератор
            return [(IsAuthenticated & IsOwner & ~IsModerator)()]
        return [(IsAuthenticated & (IsModerator | IsOwner))()]


class SubscriptionView(APIView):
    """Поставить или снять подписку на обновления курса (toggle).

    POST /api/courses/{course_id}/subscribe/:
    если подписка есть — удаляет её, если нет — создаёт.
    """

    @extend_schema(
        summary="Переключить подписку на курс",
        description=(
            "Если подписка текущего пользователя на курс уже есть — удаляет "
            "её, иначе создаёт. Возвращает итоговое состояние подписки."
        ),
        request=None,
        responses={
            200: SubscriptionResponseSerializer,
            401: OpenApiResponse(description="Не авторизован."),
            404: OpenApiResponse(description="Курс не найден."),
        },
    )
    def post(self, request, course_id):
        course = get_object_or_404(Course, pk=course_id)
        subscription, created = Subscription.objects.get_or_create(
            user=request.user, course=course
        )
        if created:
            message = "подписка добавлена"
        else:
            subscription.delete()
            message = "подписка удалена"
        return Response({"message": message, "is_subscribed": created})
