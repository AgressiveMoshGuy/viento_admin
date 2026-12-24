#!/bin/sh
set -e
if [ ! -w "$(dirname "$ADMIN_DB_PATH")" ] || { [ -e "$ADMIN_DB_PATH" ] && [ ! -w "$ADMIN_DB_PATH" ]; }; then
  echo "Нет прав на запись в $ADMIN_DB_PATH. Один раз выполните: docker compose run --rm --user root admin chown -R app /data" >&2
  exit 1
fi
python manage.py migrate --noinput
# Процесс один: кеш каталога, счётчик неудачных входов и ключ API лежат в его памяти.
exec gunicorn config.wsgi --bind 0.0.0.0:8001 --workers 1 --threads 8 --timeout 60 --worker-tmp-dir /dev/shm --access-logfile -
