FROM python:3.14-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ADMIN_DB_PATH=/data/db.sqlite3

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . ./
RUN DJANGO_DEBUG=1 python manage.py collectstatic --noinput \
    && adduser -D -u 1000 app \
    && install -d -o app -g app /data

USER app
EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD hosts="${DJANGO_ALLOWED_HOSTS:-localhost}"; \
      wget -qO /dev/null --header "Host: ${hosts%%,*}" --header "X-Forwarded-Proto: https" http://127.0.0.1:8001/login/

CMD ["sh", "start.sh"]
