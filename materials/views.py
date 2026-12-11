from rest_framework import generics, viewsets

from .models import Course, Lesson
from .serializers import CourseSerializer, LessonSerializer


class CourseViewSet(viewsets.ModelViewSet):
    """Полный CRUD для курсов: list, create, retrieve, update, destroy."""

    queryset = Course.objects.prefetch_related("lessons").all()
    serializer_class = CourseSerializer


class LessonListCreateAPIView(generics.ListCreateAPIView):
    """Список уроков и создание нового урока."""

    queryset = Lesson.objects.all()
    serializer_class = LessonSerializer


class LessonRetrieveUpdateDestroyAPIView(
    generics.RetrieveUpdateDestroyAPIView
):
    """Получение, изменение и удаление одного урока."""

    queryset = Lesson.objects.all()
    serializer_class = LessonSerializer
