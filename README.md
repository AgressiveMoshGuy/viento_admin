# Django Admin API Backoffice (MVP)

Минимальная отдельная админка на Django, которая работает с каталогом через Go API.

## Что есть в MVP

- Поиск товаров через `GET /api/catalog/search`
- Просмотр карточки товара через `GET /api/catalog/items/{sku}`
- Создание товара через `POST /api/admin/items`
- Редактирование товара через `POST /api/admin/items/edit/{sku}`

## Быстрый старт

```bash
cd viento_admin
make run
```

Откройте: `http://localhost:8001/`

## Запуск в Docker (с томом для базы админки)

У админки своя SQLite-база (пользователи, сессии, журнал Django). Товары в ней не хранятся: они в Go API.
В `docker-compose.yaml` файл базы лежит в именованном томе `admin_data`, поэтому не пропадает при перезапуске
и пересборке контейнера.

```bash
cp .env.example .env          # один раз
docker compose up --build
docker compose exec admin python manage.py createsuperuser   # один раз
```

Админка откроется на `http://localhost:8001/`. Go API по умолчанию ищется на этом же компьютере
(`host.docker.internal:8080`), адрес меняется в `.env`.
`docker compose down` оставляет данные, `docker compose down -v` стирает том.
Без Docker админка работает на файле `db.sqlite3` (`make run`).

## Переменные окружения

- `ADMIN_DB_PATH` (путь к файлу SQLite; по умолчанию `db.sqlite3` в папке проекта, в Docker `/data/db.sqlite3`)
- `GO_API_BASE_URL` (по умолчанию `http://localhost:8080/api`)
- `GO_API_USERNAME`, `GO_API_PASSWORD` (логин и пароль API: админка сама получает и обновляет ключ)
- `GO_API_TOKEN` (готовый ключ для локального запуска, если логин и пароль не заданы; живёт сутки)
- `DJANGO_SECRET_KEY` (без отладки обязателен: без него или с ключом из примера админка не запускается)
- `DJANGO_DEBUG` (по умолчанию выключена; `make` и `docker-compose.yaml` включают её для локального запуска)
- `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE` (без отладки включены; ставьте `0`, если админка открывается по `http`, иначе войти не получится)
- `DJANGO_ALLOWED_HOSTS` (по умолчанию `localhost,127.0.0.1`)
- `DJANGO_CSRF_TRUSTED_ORIGINS` (по умолчанию `http://localhost:8001,http://127.0.0.1:8001`)

Пример:

```bash
GO_API_BASE_URL=http://localhost:8080/api GO_API_TOKEN=your_token make run
```

## Проверки

```bash
make test       # только тесты
make check      # тесты, manage.py check, миграции и линтер
```

Тест контракта сверяет запросы админки с `catalog_admin/api_contract.json`. Это выдержка из `openapi.yaml` каталога:
только те ручки и поля, которые нужны админке. Когда API меняется, обновите её:

```bash
make contract OPENAPI=../viento/openapi.yaml
```

## Запуск на сервере

Образ запускает gunicorn от пользователя `app`, стили отдаёт сам. Нужны `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`,
`DJANGO_CSRF_TRUSTED_ORIGINS`, `GO_API_BASE_URL`, `GO_API_USERNAME` и `GO_API_PASSWORD`.

Раньше контейнер работал от root, и файлы в томе принадлежат ему. При первом обновлении один раз отдайте их новому пользователю:

```bash
docker compose run --rm --user root admin chown -R app /data
```

Процесс gunicorn один, потоков восемь. Если понадобится больше процессов, сначала вынесите кеш из памяти:
в нём каталог и счётчик неудачных входов.

## Первый вход

Создайте админа:

```bash
cd viento_admin
make superuser
```

## Права и журнал

Сотруднику нужен флаг «Статус персонала» и право в карточке пользователя:

- «Смотреть каталог»: список, карточки, качество каталога.
- «Менять каталог»: то же и создание и правка товаров.

У суперпользователя есть оба права. Кто и что менял, видно в разделе «Записи в журнале» (право «Can view log entry»).
После пяти неверных паролей вход под этим именем закрывается на 5 минут.
