# Развёртывание LMS API на сервере

Инструкция рассчитана на чистый VPS с Ubuntu 24.04 LTS.
Итоговая схема:

```
Интернет → nginx (порт 80) → Gunicorn (web:8000) → Django/DRF
                ├── /static/  → том static_data (collectstatic)
                └── /media/   → том media_data
                          web → db (PostgreSQL), redis → celery_worker, celery_beat
```

Снаружи открыты только SSH и HTTP(S). PostgreSQL, Redis, Gunicorn и Celery
портов наружу не публикуют — они доступны только внутри compose-сети.

## 1. Подготовка сервера

1. Создайте VPS (например, Ubuntu 24.04 LTS, минимум 1 vCPU / 2 ГБ RAM)
   и запомните его IP.
2. На локальной машине создайте SSH-ключ для деплоя:

   ```bash
   ssh-keygen -t ed25519 -C "drf-deploy" -f ~/.ssh/drf_deploy
   ```

   Пароль на ключ лучше не ставить: ключ используется в GitHub Actions
   без интерактивного ввода.
3. Войдите на сервер под root и создайте пользователя для деплоя:

   ```bash
   adduser deploy
   usermod -aG sudo deploy
   mkdir -p /home/deploy/.ssh
   chmod 700 /home/deploy/.ssh
   ```

4. Добавьте публичный ключ `~/.ssh/drf_deploy.pub` в
   `/home/deploy/.ssh/authorized_keys`:

   ```bash
   echo "ssh-ed25519 AAAA... drf-deploy" >> /home/deploy/.ssh/authorized_keys
   chown -R deploy:deploy /home/deploy/.ssh
   chmod 600 /home/deploy/.ssh/authorized_keys
   ```

5. Закройте вход по паролю в `/etc/ssh/sshd_config`:

   ```text
   PasswordAuthentication no
   KbdInteractiveAuthentication no
   PermitRootLogin prohibit-password
   ```

   ```bash
   systemctl restart ssh
   ```

   Перед перезапуском проверьте в отдельном терминале, что вход по ключу
   под `deploy` работает — иначе можно потерять доступ.

6. Настройте файрвол:

   ```bash
   ufw allow OpenSSH
   ufw allow 80/tcp
   ufw allow 443/tcp     # понадобится при подключении HTTPS
   ufw enable
   ufw status
   ```

7. По желанию — защита от перебора паролей:

   ```bash
   apt install -y fail2ban
   systemctl enable --now fail2ban
   ```

## 2. Установка Docker

```bash
apt install -y git curl
curl -fsSL https://get.docker.com | sh
usermod -aG docker deploy
```

Перезайдите под `deploy`, чтобы применилась группа, и проверьте:

```bash
docker --version
docker compose version
```

## 3. Клонирование проекта

```bash
sudo mkdir -p /opt/drf-courses
sudo chown deploy:deploy /opt/drf-courses
git clone https://github.com/lidiar8r-ops/drf-courses.git /opt/drf-courses
cd /opt/drf-courses
git checkout develop
```

Каталог `/opt/drf-courses` — тот, из которого workflow обновляет код.
Если выберете другой путь, замените его в `.github/workflows/deploy.yml`
(переменная `APP_DIR`).

## 4. GitHub Secrets

В репозитории: **Settings → Secrets and variables → Actions → New repository secret**.

| Секрет | Значение |
|---|---|
| `SERVER_HOST` | IP-адрес сервера (или домен) |
| `SERVER_USER` | `deploy` |
| `SSH_PRIVATE_KEY` | содержимое `~/.ssh/drf_deploy` (закрытый ключ целиком) |
| `DJANGO_SECRET_KEY` | новый ключ Django (команда ниже) |
| `POSTGRES_PASSWORD` | пароль БД: буквы и цифры, без `@ : / # %` |
| `STRIPE_SECRET_KEY` | тестовый ключ Stripe `sk_test_...` |
| `GHCR_USER` | ваш логин GitHub (для скачивания образа) |
| `GHCR_TOKEN` | personal access token со scope `read:packages` |

Сгенерировать секретный ключ Django:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Создать `GHCR_TOKEN`: **GitHub → Settings → Developer settings → Personal
access tokens → Tokens (classic) → Generate new token**, отметить только
`read:packages`. Токен нужен серверу, чтобы скачивать приватный образ
из GitHub Container Registry.

Файл `.env` на сервере вручную не создаётся: workflow собирает его из
секретов при каждом деплое, поэтому пароли не лежат в репозитории и
не остаются в истории команд.

## 5. Первый деплой

1. Запушьте ветку `develop` (или нажмите **Actions → CI/CD → Run workflow**,
   выбрав ветку `develop`).
2. Workflow выполнит: тесты → линт → сборку образа в GHCR → деплой.
3. Деплой сам проверит доступность: `curl http://127.0.0.1/api/schema/`
   внутри сервера. Если приложение не ответило за 30 секунд, job падает
   и выводит логи `web` и `nginx`.

## 6. Проверка

- `http://<IP>/api/` — API;
- `http://<IP>/api/docs/` — Swagger UI;
- `http://<IP>/api/redoc/` — ReDoc;
- `http://<IP>/admin/` — админка (статика должна грузиться — это проверка
  связки nginx + collectstatic).

Состояние контейнеров:

```bash
cd /opt/drf-courses
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f web
```

Все сервисы имеют `restart: unless-stopped`: контейнер перезапускается
после падения и после перезагрузки сервера.

## 7. Обновление и откат

Обновление — это обычный push в `develop`: workflow пересобирает образ
и перезапускает контейнеры.

Откат на предыдущую версию: в `.env` на сервере замените тег образа на
коммит (`IMAGE_NAME=ghcr.io/lidiar8r-ops/drf-courses:<sha>`), затем

```bash
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

Теги `sha` публикуются при каждой сборке — историю можно смотреть
в разделе **Packages** репозитория.

## 8. HTTPS (по желанию)

1. Привяжите домен к IP сервера (A-запись).
2. Добавьте в `.env`: `ALLOWED_HOSTS=<IP>,<домен>,web` и
   `CSRF_TRUSTED_ORIGINS=https://<домен>`.
3. Получите сертификат (например, через `certbot` в отдельном контейнере
   или на хосте) и добавьте в `nginx/default.conf` `listen 443 ssl;`
   с путями к сертификатам, а в `docker-compose.prod.yml` — публикацию
   порта `443:443` и том с сертификатами.

Для учебного задания достаточно HTTP по IP: критерий «доступно по IP/домену»
выполняется.

## 9. Диагностика

```bash
docker compose -f docker-compose.prod.yml ps          # статусы
docker compose -f docker-compose.prod.yml logs -f      # все логи
docker compose -f docker-compose.prod.yml logs web     # только Django
docker stats                                           # ресурсы
ss -tlnp                                               # какие порты слушают
```

Частые проблемы:

- **`permission denied (publickey)`** — в `SSH_PRIVATE_KEY` попал не тот
  ключ или потеряны переводы строк; в секрет вставляется файл целиком,
  включая строки `-----BEGIN/END OPENSSH PRIVATE KEY-----`.
- **`unauthorized` при `docker compose pull`** — истёк `GHCR_TOKEN` или
  у токена нет `read:packages`.
- **502 от nginx** — контейнер `web` ещё стартует; смотрите
  `docker compose ... logs web`.
- **`Invalid HTTP_HOST header`** — IP/домен отсутствует в `ALLOWED_HOSTS`;
  он подставляется из `SERVER_HOST`, при смене адреса обновите секрет.
