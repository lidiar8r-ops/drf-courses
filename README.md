# Online Courses API


Учебный REST API для онлайн-курсов на Django + Django REST Framework:
кастомный пользователь с авторизацией по email, курсы и уроки с полным CRUD,
платежи с фильтрацией и сортировкой, JWT-авторизация и разграничение прав
доступа (модераторы и владельцы объектов). Ссылки на видео проходят
валидацию, на курсы можно подписаться, списки отдаются постранично,
API покрыт тестами, документация генерируется автоматически,
курсы можно оплачивать через Stripe, а фоновые задачи выполняет Celery
(рассылка писем об обновлении курсов и блокировка неактивных пользователей).

**Автор:** Рыбина Лидия  
**Дата:** 14.12.2026

> **Ветка:** `feature/lms_celery` — Celery, рассылка писем подписчикам
> и периодическая блокировка неактивных пользователей.

## Стек

- Python 3.13 (требуется 3.12+: на Django 6.1 более старые версии не запустятся)
- Django 6.1
- Django REST Framework 3.18
- djangorestframework-simplejwt 5.5 (JWT-аутентификация)
- django-filter 26.2 (фильтрация и сортировка)
- drf-spectacular 0.30 (документация API, OpenAPI 3)
- stripe 17.1 (оплата курсов через Stripe)
- celery 5.7 + redis 8.2 (фоновые и периодические задачи)
- SQLite (база по умолчанию)
- Pillow (загрузка картинок)
- coverage 7.18 (отчёт покрытия тестами, dev)

## Структура проекта

```
config/      — настройки проекта, корневые маршруты, celery.py
users/       — кастомная модель User (вход по email), платежи, профиль
users/tasks.py — блокировка неактивных пользователей (celery-beat)
users/services/stripe_service.py — сервисные функции Stripe
materials/   — модели Course, Lesson и Subscription, права доступа,
               валидаторы ссылок, пагинаторы, контроллеры
materials/tasks.py — рассылка писем подписчикам об обновлении курса
manage.py
requirements.txt
coverage-report.txt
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

Для фоновых задач (необязательно для работы API) нужны Redis, worker
и планировщик beat — см. раздел «Фоновые задачи (Celery)».

### Запуск через Docker Compose

Все части проекта — PostgreSQL, Redis, Django, Celery worker и beat —
поднимаются одной командой:

```bash
cp .env.template .env       # заполнить STRIPE_SECRET_KEY
docker compose up -d --build
```

API доступно по адресу `http://127.0.0.1:8000/api/`,
документация — `http://127.0.0.1:8000/api/docs/`,
админка — `http://127.0.0.1:8000/admin/`.

Полезные команды:

```bash
docker compose ps                # статус контейнеров
docker compose logs -f web       # логи Django
docker compose exec web bash     # shell внутри контейнера
docker compose down              # остановить контейнеры
docker compose down -v           # остановить и удалить тома (данные БД)
```

Как устроен `docker-compose.yml`:

- `db` — PostgreSQL 16, том `postgres_data`; наружу не публикуется (`expose`),
  доступен только внутри compose-сети по имени сервиса;
- `redis` — Redis 7 с сохранением данных в том `redis_data` (`appendonly`);
- `web` — Django (`migrate` + `runserver`), единственный сервис с `ports`;
- `celery_worker` и `celery_beat` — обработка и расписание фоновых задач;
- `media_data` — загруженные пользователями файлы (`media/`).

Данные в томах переживают перезапуск и пересоздание контейнеров.
Все настройки читаются из `.env` (`env_file` у каждого сервиса).

Этот файл — для локальной разработки (`runserver`). На сервере используется
`docker-compose.prod.yml` — см. «Production: Docker + Nginx + Gunicorn».

### Production: Docker + Nginx + Gunicorn

Production-стек описан в `docker-compose.prod.yml`:

- `web` запускается не через `runserver`, а под **Gunicorn**
  (`gunicorn config.wsgi:application`) — см. `Dockerfile`;
- **nginx** — единственный сервис с опубликованным портом (80), проксирует
  запросы к `web:8000` и раздаёт `/static/` и `/media/` напрямую из томов
  (`nginx/default.conf`);
- PostgreSQL, Redis и Celery наружу не публикуются (`expose`);
- у всех сервисов `restart: unless-stopped` — авто-перезапуск после падения
  и после перезагрузки сервера;
- при старте контейнера `web` `entrypoint.sh` применяет миграции и собирает
  статику (`collectstatic`); Celery-контейнеры используют тот же образ,
  но базу не трогают.

Запуск локально для проверки:

```bash
cp .env.template .env
docker compose -f docker-compose.prod.yml up -d --build
```

Полная инструкция по серверу (SSH-ключи, файрвол, GitHub Secrets, первый
деплой) — в [docs/DEPLOY.md](docs/DEPLOY.md).

### CI/CD (GitHub Actions)

Workflow `.github/workflows/deploy.yml` при каждом push и pull request:

1. **тесты** — `python manage.py test materials users`;
2. **линт** — `flake8` (конфиг `.flake8`);
3. **сборка** — Docker-образ публикуется в GitHub Container Registry
   (только push в `develop`);
4. **деплой** — по SSH: обновление кода в `/opt/drf-courses`, генерация
   `.env` из GitHub Secrets, `docker compose pull/up` и проверка ответа
   приложения.

Падение тестов или линта останавливает конвейер: деплой выполняется только
после зелёной сборки. Ветки `main` проходят тесты и линт, но не деплоятся.

## Документация API

Схема OpenAPI 3 генерируется библиотекой `drf-spectacular` прямо из кода
(`DEFAULT_SCHEMA_CLASS` в `REST_FRAMEWORK`). Доступны три адреса:

| Адрес | Что отдаёт |
|---|---|
| `/api/schema/` | схема OpenAPI 3 (YAML/JSON) |
| `/api/docs/` | Swagger UI — интерактивная документация |
| `/api/redoc/` | ReDoc — документация для чтения |

В Swagger UI есть кнопка **Authorize**: вставьте туда access-токен
(без слова `Bearer`), и запросы можно выполнять прямо со страницы.

Автоматически описываются все эндпоинты: параметры, тела запросов,
ответы и коды ошибок. Нестандартные контроллеры описаны вручную через
`@extend_schema`:

- `POST /api/courses/{id}/subscribe/` — переключатель подписки
  (`SubscriptionResponseSerializer` в `materials/serializers.py`);
- `POST /api/payments/{id}/pay/` и `GET /api/payments/{id}/status/` —
  оплата через Stripe, с описанием ошибок `400/403/404/502`.

Проверить схему без запуска сервера:

```bash
python manage.py spectacular --file schema.yaml
```

Команда выводит предупреждения о местах, которые не удалось описать
автоматически — у проекта их нет.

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
| owner | ForeignKey(User), назначается автоматически при создании |
| updated_at | DateTimeField, `auto_now` | время последнего обновления — по нему решается, отправлять ли письма подписчикам |

### Lesson (`materials`)

| Поле | Тип | Особенности |
|---|---|---|
| course | ForeignKey(Course) | связь «много уроков — один курс», `related_name="lessons"` |
| owner | ForeignKey(User) | владелец; назначается автоматически при создании |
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
| stripe_product_id | CharField | id продукта в Stripe (заполняется действием `pay`) |
| stripe_price_id | CharField | id цены в Stripe |
| stripe_session_id | CharField | id сессии оплаты Checkout |
| payment_link | URLField | ссылка на оплату для пользователя |
| status | CharField | статус оплаты: `pending`, `paid`, `expired`, `canceled` |

Ограничение `payment_exactly_one_target` на уровне БД гарантирует,
что у платежа заполнен ровно один из полей `course` / `lesson`.
Поля Stripe доступны только для чтения через CRUD — их заполняют
действия `pay` и `status`.

### Subscription (`materials`)

Подписка пользователя на обновления курса.

| Поле | Тип | Особенности |
|---|---|---|
| user | ForeignKey(User) | подписчик, `related_name="subscriptions"` |
| course | ForeignKey(Course) | курс, `related_name="subscriptions"` |

Пара «пользователь — курс» уникальна: ограничение
`unique_user_course_subscription` не даёт завести дубликат подписки.

## Валидация данных

Поле `video_link` принимает только ссылки на YouTube. Валидатор
`validate_youtube_link` лежит в `materials/validators.py` и подключён
к полю сериализатора урока через `extra_kwargs`. Разрешены домен
`youtube.com` (включая поддомены `www.` и `m.`) и короткие ссылки
`youtu.be`; пустое значение допустимо — ссылка необязательна.

На ссылки на сторонние платформы (`stepik.org`, личные сайты и т.п.)
API отвечает `400`:

```json
{
  "video_link": ["Ссылка на видео должна вести на YouTube (youtube.com или youtu.be)."]
}
```

## Авторизация и права доступа

Все эндпоинты закрыты JWT-аутентификацией (`djangorestframework-simplejwt`):
`DEFAULT_AUTHENTICATION_CLASSES` и `DEFAULT_PERMISSION_CLASSES`
(`IsAuthenticated`) заданы на уровне проекта. Без токена доступны только
регистрация и работа с токенами:

| Метод | URL | Действие | Доступ |
|---|---|---|---|
| POST | `/api/users/` | регистрация | без авторизации |
| POST | `/api/token/` | пара access/refresh | без авторизации |
| POST | `/api/token/refresh/` | обновление access | без авторизации |

Получение токенов:

```bash
curl -X POST http://127.0.0.1:8000/api/token/ \
  -H "Content-Type: application/json" \
  -d '{"email": "student@example.com", "password": "your-password"}'
```

В ответе приходят `access` и `refresh`. Дальше запросы идут с заголовком
`Authorization: Bearer <access>`; access живёт 60 минут, refresh — сутки.

### Группа модераторов

Группа `moderators` создаётся фикстурой:

```bash
python manage.py loaddata groups
```

Назначение пользователей в группу — через админ-панель
(`/admin/` → Пользователи → Группы).

### Права на курсы и уроки

| Действие | Обычный пользователь | Модератор |
|---|---|---|
| список | только свои объекты | все объекты |
| просмотр | только свои | любые |
| создание | да | **нет** |
| изменение | только свои | любые |
| удаление | только свои | **нет** |

Правила реализованы в `materials/permissions.py`: `IsModerator` проверяет
членство в группе `moderators` через
`request.user.groups.filter(name="moderators").exists()`, `IsOwner` —
совпадение `owner` объекта с текущим пользователем. У курсов права
разделены по `action` через `get_permissions()`, у уроков — по HTTP-методу.
Модератор не может создавать и удалять объекты, даже если он их владелец.
Владелец при создании проставляется автоматически в `perform_create()`.

## Эндпоинты

### Курсы — `ModelViewSet` + `DefaultRouter`

| Метод | URL | Действие |
|---|---|---|
| GET | `/api/courses/` | список курсов |
| POST | `/api/courses/` | создание курса |
| GET | `/api/courses/{id}/` | один курс |
| PUT / PATCH | `/api/courses/{id}/` | изменение курса |
| DELETE | `/api/courses/{id}/` | удаление курса |
| POST | `/api/courses/{id}/subscribe/` | подписка / отписка (toggle) |

Один `CourseSerializer` отдаёт сразу три поля:

- `lessons_count` — количество уроков, реализовано через `SerializerMethodField()`;
- `lessons` — вложенный список уроков через `LessonSerializer(many=True, read_only=True)`;
- `is_subscribed` — подписан ли текущий пользователь на обновления курса.

Уроки подгружаются через `prefetch_related`, а признак подписки — одним
`EXISTS`-запросом на весь список, поэтому ни счётчик, ни флаг
не порождают запрос на каждый курс.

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
  ],
  "is_subscribed": false
}
```

### Подписка на курс

`POST /api/courses/{id}/subscribe/` работает как переключатель: если подписка
есть — удаляет её, если нет — создаёт. Контроллер — `APIView`
(`SubscriptionView`), доступен только авторизованным.
Ответ содержит сообщение и текущее состояние:

```json
{"message": "подписка добавлена", "is_subscribed": true}
```

Повторный запрос вернёт:

```json
{"message": "подписка удалена", "is_subscribed": false}
```

Если курса с таким id нет — `404`.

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

### Оплата через Stripe

| Метод | URL | Действие |
|---|---|---|
| POST | `/api/payments/{id}/pay/` | создать продукт, цену и сессию оплаты в Stripe |
| GET | `/api/payments/{id}/status/` | проверить статус оплаты в Stripe |

Оба действия доступны только владельцу платежа (или суперпользователю).
`pay` работает только для платежей за курс: `lesson`-платежи получают `400`.

## Оплата курсов через Stripe

Взаимодействие со Stripe собрано в `users/services/stripe_service.py`:
`create_product`, `create_price`, `create_checkout_session`,
`retrieve_session`. Ошибки Stripe превращаются в `StripeServiceError`,
на который API отвечает `502` с текстом ошибки.

### Как получить тестовый ключ

1. Зарегистрироваться на <https://dashboard.stripe.com/register> —
   подтверждать аккаунт для тестового режима не нужно.
2. Открыть <https://dashboard.stripe.com/test/apikeys>
   (раздел **Test mode** должен быть включён).
3. Скопировать **Secret key** — он начинается с `sk_test_...`.
4. Вписать его в `.env`:

   ```dotenv
   STRIPE_SECRET_KEY=sk_test_ваш_ключ
   ```

Ключ хранится только в `.env` (в репозиторий не попадает);
`.env.template` содержит пустое значение.

### Как проходит оплата

1. `POST /api/payments/{id}/pay/` создаёт в Stripe продукт (название и
   описание курса), цену и сессию Checkout.
2. Сумма переводится в копейки: `150.00` → `15000` — Stripe принимает
   `unit_amount` в минимальных единицах валюты (`amount_to_stripe()`).
3. id продукта, цены и сессии, ссылка на оплату и статус `pending`
   сохраняются в модели платежа.
4. В ответе приходит платёж целиком — ссылка на оплату в поле
   `payment_link`:

   ```json
   {
     "id": 7,
     "user": 1,
     "payment_date": "2026-12-01",
     "course": 3,
     "lesson": null,
     "amount": "150.00",
     "payment_method": "transfer",
     "stripe_product_id": "prod_...",
     "stripe_price_id": "price_...",
     "stripe_session_id": "cs_test_...",
     "payment_link": "https://checkout.stripe.com/c/pay/cs_test_...",
     "status": "pending"
   }
   ```

5. Пользователь переходит по `payment_link` и платит тестовой картой,
   например `4242 4242 4242 4242`, срок — любая будущая дата, CVC —
   любые три цифры (список карт:
   <https://docs.stripe.com/testing#cards>).
6. Повторный `pay` не создаёт дубликаты — возвращает сохранённую ссылку.

Проверка статуса (дополнительное задание) — `GET /api/payments/{id}/status/`
обращается к Stripe (Session Retrieve) по сохранённому `stripe_session_id`,
обновляет `status` в модели и отдаёт данные сессии:

```json
{
  "payment": {"id": 7, "...": "...", "status": "paid"},
  "stripe_status": "complete",
  "payment_status": "paid"
}
```

Соответствие статусов: Stripe `complete`/`paid` → `paid`,
`expired` → `expired`, `open` → `pending`.

Страницы, куда Stripe возвращает пользователя после оплаты и отмены,
задаются в `.env` (`STRIPE_SUCCESS_URL`, `STRIPE_CANCEL_URL`):

| Адрес | Страница |
|---|---|
| `/api/payments/success/` | «Оплата прошла успешно» |
| `/api/payments/cancel/` | «Оплата отменена» |

Обе страницы открыты без авторизации (`PaymentSuccessPage`,
`PaymentCancelPage` в `users/views.py`). Тестовая оплата картой
`4242 4242 4242 4242` проходит полностью: Stripe возвращает на
success-страницу, а `GET .../status/` показывает `paid`.

### Пользователи — `ModelViewSet` + `DefaultRouter`

| Метод | URL | Действие |
|---|---|---|
| POST | `/api/users/` | регистрация (без авторизации) |
| GET | `/api/users/` | список пользователей |
| GET | `/api/users/{id}/` | профиль |
| PUT / PATCH | `/api/users/{id}/` | редактирование своего профиля |
| DELETE | `/api/users/{id}/` | удаление своего профиля |

Свой профиль отдаётся полным (`UserSerializer`): с фамилией и историей
платежей через `PaymentHistorySerializer` — дата, сумма, способ оплаты и
названия оплаченного курса или урока. Чужой профиль — только общая
информация (`UserPublicSerializer`): без фамилии, пароля и платежей.
Редактировать и удалять можно только свой профиль (`IsSelf`
в `users/permissions.py`).

При регистрации проверяются уникальность email (в том числе без учёта
регистра) и надёжность пароля стандартными валидаторами Django.

## Фоновые задачи (Celery)

Фоновые и периодические задачи выполняет Celery с брокером Redis.
Адреса брокера и хранилища результатов задаются в `.env`
(`CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`), настройки Celery —
в `config/settings.py` с префиксом `CELERY_`, приложение — в
`config/celery.py`.

Таймзона Celery (`CELERY_TIMEZONE`) равна `TIME_ZONE` приложения — иначе
beat запускал бы задачи не в то время. Сейчас это `UTC`.

### Запуск

Для фоновых задач нужен Redis — подойдёт установленный сервер или
Memurai для Windows. Адрес брокера задаётся в `.env`
(`CELERY_BROKER_URL`), от способа запуска сервера проект не зависит.

Worker (Windows требует `--pool=solo`):

```bash
celery -A config worker -l info --pool=solo
```

Планировщик периодических задач:

```bash
celery -A config beat -l info
```

Для работы API Redis не нужен: задачи ставятся в очередь только при
обновлении курса или урока. Чтобы проверить задачи без Redis, задайте
`CELERY_TASK_ALWAYS_EAGER=True` — они выполнятся синхронно в процессе
Django.

### Рассылка писем подписчикам

Задача `materials.tasks.send_course_update_email(course_id)` выбирает
подписки курса и отправляет каждому активному подписчику отдельное письмо
(`send_mail`, отправитель `DEFAULT_FROM_EMAIL`). Вызывается из контроллеров
через `.delay()` — строго после успешного сохранения:

- `CourseViewSet.perform_update` — после обновления курса;
- `LessonRetrieveUpdateDestroyAPIView.perform_update` — после обновления
  урока, но только если сам курс не обновлялся больше 4 часов
  (`timezone.now() - course.updated_at > timedelta(hours=4)`).
  После рассылки `course.updated_at` фиксируется, поэтому серия правок
  уроков порождает одно письмо, а не письмо на каждое изменение.

Время последнего обновления хранится в `Course.updated_at` (`auto_now`).

### Блокировка неактивных пользователей

Задача `users.tasks.block_inactive_users` (периодическая) блокирует
пользователей, не заходивших больше месяца:

```python
time_off = timezone.now() - timedelta(days=30)
User.objects.filter(is_active=True, last_login__lt=time_off).update(
    is_active=False
)
```

Обновление — одним запросом (батчем), без поштучных `save()`. Расписание —
в `CELERY_BEAT_SCHEDULE`: каждый день в 03:00 по таймзоне приложения.
Пользователи, ни разу не входившие (`last_login` = `NULL`), не блокируются.

При входе через JWT поле `last_login` обновляется
(`SIMPLE_JWT["UPDATE_LAST_LOGIN"] = True`), иначе задача не увидела бы
активности пользователей.

Проверить задачи вручную:

```bash
python manage.py shell -c "from materials.tasks import send_course_update_email; send_course_update_email.delay(1)"
python manage.py shell -c "from users.tasks import block_inactive_users; block_inactive_users.delay()"
```

## Пагинация

Списки курсов и уроков отдаются постранично. Пагинаторы лежат
в `materials/paginators.py` и подключены через `pagination_class`:

| Список | Класс | `page_size` | `page_size_query_param` | `max_page_size` |
|---|---|---|---|---|
| курсы | `CoursePagination` | 5 | `page_size` | 50 |
| уроки | `LessonPagination` | 10 | `page_size` | 50 |

Номер страницы — параметр `page`, размер страницы клиент может задать
через `page_size` (не больше `max_page_size`). Ответ в формате
`PageNumberPagination`:

```json
{
  "count": 12,
  "next": "http://127.0.0.1:8000/api/courses/?page=2",
  "previous": null,
  "results": ["..."]
}
```

Примеры: `?page=2`, `?page_size=20`.

## Примеры запросов

Регистрация:

```bash
curl -X POST http://127.0.0.1:8000/api/users/ \
  -H "Content-Type: application/json" \
  -d '{"email": "new@example.com", "password": "StrongPass123!", "first_name": "Иван"}'
```

Дальше во всех примерах подразумевается заголовок
`Authorization: Bearer <access>`.

Создание курса с превью (multipart):

```bash
curl -X POST http://127.0.0.1:8000/api/courses/ \
  -H "Authorization: Bearer <access>" \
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

Ссылка не на YouTube — ответ `400`:

```bash
curl -X POST http://127.0.0.1:8000/api/lessons/ \
  -H "Content-Type: application/json" \
  -d '{"course": 1, "title": "Введение", "video_link": "https://stepik.org/lesson/123"}'
```

Подписка на курс (повторный запрос снимает подписку):

```bash
curl -X POST http://127.0.0.1:8000/api/courses/3/subscribe/
```

Пагинация курсов:

```bash
curl "http://127.0.0.1:8000/api/courses/?page=2&page_size=3"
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

## Тесты

```bash
python manage.py test materials users
```

89 тестов в `materials/tests.py` и `users/tests.py`. Данные готовятся
в `setUp`, пользователи аутентифицируются через
`APIClient.force_authenticate()`. Задачи Celery в тестах выполняются
синхронно (`CELERY_TASK_ALWAYS_EAGER`) или замоканы. Проверяются:

- валидатор ссылок: YouTube проходит, сторонние ресурсы — `400`;
- CRUD уроков и курсов для владельца, чужого пользователя и модератора;
- подписка на курс: добавление, удаление, `404`, признак `is_subscribed`;
- пагинация курсов и уроков, параметр `page_size`;
- регистрация, JWT-токены, профили и платежи (дополнительное задание);
- оплата через Stripe (Stripe замокан): перевод суммы в копейки,
  сохранение id продукта/цены/сессии и ссылки, повторный вызов `pay`,
  ошибки `400/403/502`, проверка статуса и его синхронизация с моделью;
- страницы возврата Stripe (`success`/`cancel`) открываются без авторизации;
- рассылка при обновлении курса: задача ставится после успешного
  сохранения и не ставится при ошибке валидации; письма каждому
  активному подписчику, неактивные пропускаются;
- обновление урока: письмо уходит, только если курс не обновлялся больше
  4 часов; повторные правки в окне 4 часов не дублируют рассылку;
- блокировка неактивных пользователей: батчевое обновление `is_active`,
  порог 30 дней, повторный запуск и настройки beat.

Отчёт покрытия:

```bash
coverage run --source=materials,users,config manage.py test materials users
coverage report -m
```

Результат — **97%** (1216 инструкций, 39 не покрыто); полный отчёт сохранён
в `coverage-report.txt`. Не покрыты только `asgi.py`/`wsgi.py` (в тестах
не запускаются), часть `users/models.py` (менеджер суперпользователя)
и ветки `__str__`. Задачи Celery — 100%, `materials/views.py` — 96%:
не покрыты схемные ветки. Сервис Stripe — 98%: замоканы только сами вызовы SDK.

Те же тесты и линтер (`flake8`) запускаются в CI при каждом push и pull
request — см. «CI/CD (GitHub Actions)».

## Фикстуры

```bash
python manage.py loaddata groups     # группа moderators
python manage.py loaddata payments   # демонстрационные платежи
```

Файл `users/fixtures/groups.json` содержит группу `moderators`.
Файл `users/fixtures/payments.json` содержит 4 платежа для демонстрационной
базы проекта: пользователь `id=1`, курсы `id=3–4`, уроки `id=2–4`.
Если ваши id курсов и уроков отличаются, поправьте значения в фикстуре
или создайте платежи через API.

## Переменные окружения и секреты

Настройки читаются из `.env` через `django-environ`. Файл-образец
с безопасными значениями — `.env.template`:

```bash
cp .env.template .env
```

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DEBUG` | `True` | режим отладки |
| `SECRET_KEY` | учебный ключ из `settings.py` | подпись сессий и токенов; в production задаётся в `.env` |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | разрешённые хосты, через запятую |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | строка подключения к базе |
| `STRIPE_SECRET_KEY` | пусто | тестовый ключ Stripe `sk_test_...`; без него действия `pay`/`status` отвечают `502` |
| `STRIPE_SUCCESS_URL` | `http://localhost:8000/api/payments/success/` | куда Stripe возвращает после оплаты |
| `STRIPE_CANCEL_URL` | `http://localhost:8000/api/payments/cancel/` | куда Stripe возвращает после отмены |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | брокер сообщений Celery (Redis, db 0) |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/1` | хранилище результатов задач (Redis, db 1) |
| `DEFAULT_FROM_EMAIL` | `noreply@lms.example.com` | адрес отправителя писем подписчикам |
| `CSRF_TRUSTED_ORIGINS` | пусто | доверенные origins для HTTPS (например, `https://lms.example.com`) |
| `IMAGE_NAME` | `ghcr.io/lidiar8r-ops/drf-courses:latest` | образ приложения для `docker-compose.prod.yml` |

В репозиторий не попадают:

- `.env` и `.env.*` — переменные окружения (кроме `.env.template`);
- `*.pem`, `*.key`, `*.crt`, `*.p12`, `*.pfx`, `secrets.*`, `credentials.*` — ключи и сертификаты;
- `local_settings.py`, `*_local.py` — локальные настройки Django;
- `db.sqlite3`, `media/`, `staticfiles/` — база, загруженные и собранные файлы.

Зависимости проекта перечислены в `requirements.txt`.


Автор: Lidia Rybina (https://github.com/lidiar8r-ops)
