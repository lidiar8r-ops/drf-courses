from rest_framework import generics, viewsets
from rest_framework.permissions import IsAuthenticated

from .models import Course, Lesson
from .permissions import MODERATOR_GROUP, IsModerator, IsOwner
from .serializers import CourseSerializer, LessonSerializer


class CourseViewSet(viewsets.ModelViewSet):
    """CRUD курсов. Модератор видит и правит все курсы, но не создаёт
    и не удаляет их; остальные пользователи работают только со своими."""

    serializer_class = CourseSerializer

    def get_queryset(self):
        queryset = Course.objects.select_related("owner").prefetch_related(
            "lessons"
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

    def get_queryset(self):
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
        queryset = Lesson.objects.select_related("course", "owner")
        if self.request.user.groups.filter(name=MODERATOR_GROUP).exists():
            return queryset
        return queryset.filter(owner=self.request.user)

    def get_permissions(self):
        if self.request.method == "DELETE":
            # Удалять может только владелец-немодератор
            return [(IsAuthenticated & IsOwner & ~IsModerator)()]
        return [(IsAuthenticated & (IsModerator | IsOwner))()]
