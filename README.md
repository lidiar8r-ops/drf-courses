# Online Courses API

Учебный REST API для онлайн-курсов на Django + Django REST Framework:
кастомный пользователь с авторизацией по email, курсы и уроки с полным CRUD.

**Автор:** Рыбина Лидия  
**Дата:** 07.12.2026

> **Ветка:** `feature/home_lms` — вся реализация проекта находится в ней.

## Стек

- Python 3.13 (требуется 3.12+: на Django 6.1 более старые версии не запустятся)
- Django 6.1
- Django REST Framework 3.18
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

## Эндпоинты

### Курсы — `ModelViewSet` + `DefaultRouter`

| Метод | URL | Действие |
|---|---|---|
| GET | `/api/courses/` | список курсов |
| POST | `/api/courses/` | создание курса |
| GET | `/api/courses/{id}/` | один курс |
| PUT / PATCH | `/api/courses/{id}/` | изменение курса |
| DELETE | `/api/courses/{id}/` | удаление курса |

### Уроки — Generic-классы

| Метод | URL | Действие |
|---|---|---|
| GET | `/api/lessons/` | список уроков |
| POST | `/api/lessons/` | создание урока |
| GET | `/api/lessons/{id}/` | один урок |
| PUT / PATCH | `/api/lessons/{id}/` | изменение урока |
| DELETE | `/api/lessons/{id}/` | удаление урока |

### Пользователи (дополнительное задание)

| Метод | URL | Действие |
|---|---|---|
| GET | `/api/users/{id}/` | профиль пользователя |
| PUT / PATCH | `/api/users/{id}/` | редактирование профиля любого пользователя |

Для профиля выбран Generic-класс `RetrieveUpdateAPIView`: операция
работает с одной сущностью, и Viewset здесь дал бы лишние маршруты.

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
