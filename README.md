# Online Courses API

Учебный REST API для онлайн-курсов на Django + Django REST Framework:
кастомный пользователь с авторизацией по email, курсы и уроки с полным CRUD,
платежи с фильтрацией и сортировкой.

**Автор:** Рыбина Лидия  
**Дата:** 09.12.2026

> **Ветка:** `feature/lms_payments` — платежи и вывод уроков в курсе.

## Стек

- Python 3.13 (требуется 3.12+: на Django 6.1 более старые версии не запустятся)
- Django 6.1
- Django REST Framework 3.18
- django-filter 26.2 (фильтрация и сортировка)
- SQLite (база по умолчанию)
- Pillow (загрузка картинок)

## Структура проекта

```
config/      — настройки проекта и корневые маршруты
users/       — кастомная модель User (вход по email)
materials/   — модели Course и Lesson, их сериализаторы и контроллеры
manage.py
requirements.txt
```

## Запуск

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux / macOS
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

API доступно по адресу `http://127.0.0.1:8000/api/`,
админка — `http://127.0.0.1:8000/admin/`.

## Модели

### User (`users`)

| Поле | Тип | Особенности |
|---|---|---|
| email | EmailField | уникальный, `USERNAME_FIELD` |
| first_name | CharField | имя |
| last_name | CharField | фамилия |
| phone | CharField | телефон |
| city | CharField | город |
| avatar | ImageField | аватарка, необязательная |
| password | — | стандартное хеширование Django |
| is_active, is_staff, is_superuser, date_joined, last_login | стандартные поля | от `AbstractBaseUser` / `PermissionsMixin` |

Авторизация выполняется по email, поля `username` нет.

### Course (`materials`)

| Поле | Тип |
|---|---|
| title | CharField |
| preview | ImageField |
| description | TextField |

### Lesson (`materials`)

| Поле | Тип | Особенности |
|---|---|---|
| course | ForeignKey(Course) | связь «много уроков — один курс», `related_name="lessons"` |
| title | CharField | название |
| description | TextField | описание |
| preview | ImageField | превью |
| video_link | URLField | ссылка на видео |

### Payment (`users`)

| Поле | Тип | Особенности |
|---|---|---|
| user | ForeignKey(User) | плательщик, `related_name="payments"` |
| payment_date | DateField | дата платежа |
| course | ForeignKey(Course) | nullable; заполнен, если оплачен курс |
| lesson | ForeignKey(Lesson) | nullable; заполнен, если оплачен урок |
| amount | DecimalField | сумма платежа |
| payment_method | CharField | способ оплаты: `cash` (наличные) или `transfer` (перевод) |

Ограничение `payment_exactly_one_target` на уровне БД гарантирует,
что у платежа заполнен ровно один из полей `course` / `lesson`.

## Эндпоинты

### Курсы — `ModelViewSet` + `DefaultRouter`

| Метод | URL | Действие |
|---|---|---|
| GET | `/api/courses/` | список курсов |
| POST | `/api/courses/` | создание курса |
| GET | `/api/courses/{id}/` | один курс |
| PUT / PATCH | `/api/courses/{id}/` | изменение курса |
| DELETE | `/api/courses/{id}/` | удаление курса |

Один `CourseSerializer` отдаёт сразу два поля:

- `lessons_count` — количество уроков, реализовано через `SerializerMethodField()`;
- `lessons` — вложенный список уроков через `LessonSerializer(many=True, read_only=True)`.

Уроки подгружаются через `prefetch_related`, поэтому счётчик и список
не порождают отдельный запрос на каждый курс.

Пример ответа `GET /api/courses/3/`:

```json
{
  "id": 3,
  "title": "Python с нуля",
  "preview": "http://127.0.0.1:8000/media/materials/previews/python.png",
  "description": "Базовый курс по Python",
  "lessons_count": 2,
  "lessons": [
    {
      "id": 2,
      "course": 3,
      "title": "Введение",
      "description": "Знакомство с Python",
      "preview": null,
      "video_link": "https://www.youtube.com/watch?v=example"
    },
    {
      "id": 3,
      "course": 3,
      "title": "Типы данных",
      "description": "Числа, строки, списки",
      "preview": null,
      "video_link": "https://www.youtube.com/watch?v=example2"
    }
  ]
}
```

### Уроки — Generic-классы

| Метод | URL | Действие |
|---|---|---|
| GET | `/api/lessons/` | список уроков |
| POST | `/api/lessons/` | создание урока |
| GET | `/api/lessons/{id}/` | один урок |
| PUT / PATCH | `/api/lessons/{id}/` | изменение урока |
| DELETE | `/api/lessons/{id}/` | удаление урока |

### Платежи — `ModelViewSet` + `DefaultRouter`

| Метод | URL | Действие |
|---|---|---|
| GET | `/api/payments/` | список платежей |
| POST | `/api/payments/` | создание платежа |
| GET | `/api/payments/{id}/` | один платёж |
| PUT / PATCH | `/api/payments/{id}/` | изменение платежа |
| DELETE | `/api/payments/{id}/` | удаление платежа |

Фильтры (параметры запроса через `django-filter`):

| Параметр | Пример | Результат |
|---|---|---|
| `course` | `?course=3` | платежи за курс 3 |
| `lesson` | `?lesson=2` | платежи за урок 2 |
| `payment_method` | `?payment_method=cash` | только наличные / перевод |

Сортировка по дате оплаты через `OrderingFilter` в обоих направлениях:

- `?ordering=payment_date` — от старых к новым;
- `?ordering=-payment_date` — от новых к старым; этот порядок используется по умолчанию.

Дополнительно доступна сортировка по сумме: `?ordering=amount`.

### Пользователи (дополнительное задание)

| Метод | URL | Действие |
|---|---|---|
| GET | `/api/users/{id}/` | профиль пользователя вместе с историей платежей |
| PUT / PATCH | `/api/users/{id}/` | редактирование профиля любого пользователя |

Для профиля выбран Generic-класс `RetrieveUpdateAPIView`: операция
работает с одной сущностью, и Viewset здесь дал бы лишние маршруты.
Поле `payments` — история платежей пользователя, вложенный список через
`PaymentHistorySerializer(many=True, read_only=True)`: дата, сумма, способ
оплаты и названия оплаченного курса или урока.

## Примеры запросов

Создание курса с превью (multipart):

```bash
curl -X POST http://127.0.0.1:8000/api/courses/ \
  -F "title=Python с нуля" \
  -F "description=Базовый курс по Python" \
  -F "preview=@preview.png"
```

Создание урока:

```bash
curl -X POST http://127.0.0.1:8000/api/lessons/ \
  -H "Content-Type: application/json" \
  -d '{"course": 1, "title": "Введение", "description": "Знакомство с Python", "video_link": "https://www.youtube.com/watch?v=example"}'
```

Редактирование профиля:

```bash
curl -X PATCH http://127.0.0.1:8000/api/users/1/ \
  -H "Content-Type: application/json" \
  -d '{"city": "Москва"}'
```

Создание платежа за урок:

```bash
curl -X POST http://127.0.0.1:8000/api/payments/ \
  -H "Content-Type: application/json" \
  -d '{"user": 1, "payment_date": "2026-12-05", "lesson": 2, "amount": "3000.00", "payment_method": "cash"}'
```

Фильтрация и сортировка платежей:

```bash
# только наличные, от старых к новым
curl "http://127.0.0.1:8000/api/payments/?payment_method=cash&ordering=payment_date"

# платежи за конкретный курс
curl "http://127.0.0.1:8000/api/payments/?course=3"
```

Если в теле платежа заполнить сразу `course` и `lesson` (или не заполнить
ни одного), API вернёт `400` с пояснением.

## Фикстура платежей

```bash
python manage.py loaddata payments
```

Файл `users/fixtures/payments.json` содержит 4 платежа для демонстрационной
базы проекта: пользователь `id=1`, курсы `id=3–4`, уроки `id=2–4`.
Если ваши id курсов и уроков отличаются, поправьте значения в фикстуре
или создайте платежи через API.

## Переменные окружения и секреты

Настройки читаются из `.env` через `django-environ`. Файл-образец
с безопасными значениями — `.env.example`:

```bash
cp .env.example .env
```

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DEBUG` | `True` | режим отладки |
| `SECRET_KEY` | учебный ключ из `settings.py` | подпись сессий и токенов; в production задаётся в `.env` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | разрешённые хосты, через запятую |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | строка подключения к базе |

В репозиторий не попадают:

- `.env` и `.env.*` — переменные окружения (кроме `.env.example`);
- `*.pem`, `*.key`, `*.crt`, `*.p12`, `*.pfx`, `secrets.*`, `credentials.*` — ключи и сертификаты;
- `local_settings.py`, `*_local.py` — локальные настройки Django;
- `db.sqlite3`, `media/`, `staticfiles/` — база, загруженные и собранные файлы.

Зависимости проекта перечислены в `requirements.txt`.
