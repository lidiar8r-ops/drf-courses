# Production-образ LMS API: Django + DRF + Celery, WSGI-сервер Gunicorn.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /code

# Зависимости отдельным слоем: слой пересобирается только при изменении
# requirements.txt, а не при каждой правке кода.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Стартовый скрипт — до копирования кода, чтобы слой не пересобирался
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

COPY . .

# Повторно: COPY . . перезаписывает entrypoint.sh из контекста
# (в git у него права 644), и без этого контейнер падает
# с "exec: ./entrypoint.sh: permission denied" на Linux.
RUN chmod +x entrypoint.sh

# Непривилегированный пользователь: приложение не работает от root
RUN adduser --disabled-password --gecos "" appuser \
    && mkdir -p /code/staticfiles /code/media \
    && chown -R appuser:appuser /code
USER appuser

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
# 3 воркера — запас для одного ядра (стандартная формула 2 × CPU + 1);
# под большую нагрузку воркеры задаются флагом --workers.
CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "3", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
