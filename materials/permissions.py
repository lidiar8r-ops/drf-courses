"""Права доступа для курсов и уроков."""

from rest_framework import permissions

# Группа модераторов; создаётся фикстурой users/fixtures/groups.json
MODERATOR_GROUP = "moderators"


class IsModerator(permissions.BasePermission):
    """Пользователь состоит в группе модераторов."""

    message = "Действие доступно только модераторам."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.groups.filter(name=MODERATOR_GROUP).exists()
        )

    def has_object_permission(self, request, view, obj):
        # Нужно для корректной работы отрицания ~IsModerator
        # в проверках на уровне объекта.
        return self.has_permission(request, view)


class IsOwner(permissions.BasePermission):
    """Пользователь — владелец объекта (курса или урока)."""

    message = "Действие доступно только владельцу объекта."

    def has_object_permission(self, request, view, obj):
        return obj.owner_id == request.user.id
