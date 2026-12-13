"""Пагинаторы для списков курсов и уроков."""

from rest_framework.pagination import PageNumberPagination


class CoursePagination(PageNumberPagination):
    """Пагинация списка курсов: 5 на страницу."""

    page_size = 5
    page_size_query_param = "page_size"
    max_page_size = 50


class LessonPagination(PageNumberPagination):
    """Пагинация списка уроков: 10 на страницу."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50
