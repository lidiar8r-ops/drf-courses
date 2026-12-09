from rest_framework.generics import RetrieveUpdateAPIView

from .models import User
from .serializers import UserSerializer


class UserRetrieveUpdateAPIView(RetrieveUpdateAPIView):
    """Просмотр и редактирование профиля любого пользователя.

    Выбран Generic-класс: задаче нужна работа с одним объектом,
    поэтому полноценный Viewset дал бы лишние маршруты.
    """

    queryset = User.objects.all()
    serializer_class = UserSerializer
