# Образ приложения LMS: Django + DRF + Celery
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /code

# Зависимости отдельным слоем: слой пересобирается только при изменении
# requirements.txt, а не при каждой правке кода.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
