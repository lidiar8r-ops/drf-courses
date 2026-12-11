"""Права доступа для профиля пользователя."""

from rest_framework import permissions


class IsSelf(permissions.BasePermission):
    """Редактировать и удалять можно только свой профиль."""

    message = "Можно изменять только свой профиль."

    def has_object_permission(self, request, view, obj):
        return obj == request.user
