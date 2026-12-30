# Как выложить полную версию FlipScope в интернет

Полная версия — это Python-сервер (`server.py`): поиск, PRO-проверки подписки, аккаунты, коды активации и админка работают только на сервере. **GitHub Pages** умеет отдавать только статичные HTML/CSS/JS, поэтому полную версию туда положить нельзя.

Схема простая: **GitHub хранит код → хостинг запускает Python-сервер → у сайта появляется обычная HTTPS-ссылка**, которую можно вставить в описание репозитория (кнопка «Website» в блоке About) и в README.

В проекте уже лежат файлы для деплоя:

- `render.yaml` — автоматический деплой на Render (сервис + постоянный диск);
- `Procfile` и `railway.json` — для Railway;
- `Dockerfile` и `.dockerignore` — для VPS / Docker / Fly.io;
- сервер понимает переменные `PORT`, `FLIPSCOPE_HOST=0.0.0.0`, `FLIPSCOPE_DATA_DIR` и сам определяет публичный адрес на Render/Railway.

---

## Вариант 1. Render (проще всего, рекомендуется)

1. Залей проект на GitHub (без `.env`, `accounts.json`, `activation_codes.json`, `usage.json`).
2. Зайди на [render.com](https://render.com) → **New +** → **Blueprint**.
3. Подключи GitHub-репозиторий. Render увидит `render.yaml` и создаст:
   - веб-сервис `flipscope` (Python 3.12);
   - постоянный диск 1 ГБ, смонтированный в `/var/data` — там будут жить аккаунты, коды, usage и настройки.
4. Render попросит заполнить секретные переменные:
   - `ADMIN_PASSWORD` — пароль для входа в `/admin` (например, свой новый длинный пароль);
   - `SESSION_SECRET` Render сгенерирует сам.
5. Нажми **Apply / Deploy**. Через 2–3 минуты сайт будет доступен по адресу вида  
   `https://flipscope-xxxx.onrender.com`.
6. Открой `https://flipscope-xxxx.onrender.com/admin`, войди с `ADMIN_PASSWORD` и создай коды активации для покупателей.
7. В GitHub открой репозиторий → **About** (шестерёнка) → поле **Website** → вставь ссылку на Render. Теперь она будет кликабельной прямо со страницы репозитория.

> `render.yaml` рассчитан на платный план `starter` (нужен для постоянного диска; примерно $7/мес).  
> Если хочешь просто бесплатно посмотреть — в `render.yaml` замени `plan: starter` на `plan: free` и удали блок `disk:` (тогда аккаунты и коды могут сбрасываться при перезапуске/деплое).

## Вариант 1б. Amvera (российский хостинг, работает без VPN)

Подходит, если сайт должен открываться в РФ круглосуточно без включённого ПК. Оплата в рублях, при регистрации дают приветственный баланс.

1. Зарегистрируйся на [cloud.amvera.ru](https://cloud.amvera.ru) и создай проект **Приложение** (Python/Docker).
2. Подключи GitHub-репозиторий `FlipScope` (или загрузи код через git/интерфейс). В корне уже лежат `Dockerfile` и `amvera.yaml`.
3. Выбери тариф: для базы 18 000 объявлений лучше **«Начальный»** (500 МБ ОЗУ, 290 ₽/мес), «Пробный» (100 МБ) может не хватить по памяти.
4. В разделе **Переменные** добавь:
   - `ADMIN_PASSWORD` — пароль админки;
   - `SESSION_SECRET` — длинная случайная строка;
   - `PUBLIC_BASE_URL=https://твой-домен.amvera.io` (точный домен появится во вкладке «Домены»);
   - `CONTACT_TELEGRAM=mironvakum`, `CONTACT_WHATSAPP=79169955486`;
   - `PORT=80` (на всякий случай), `FLIPSCOPE_HOST=0.0.0.0`, `FLIPSCOPE_DATA_DIR=/data`.
5. Постоянное хранилище `/data` уже описано в `amvera.yaml` — аккаунты, коды и usage сохранятся при перезапуске.
6. Во вкладке **Домены** включи публичный домен и SSL. Проверь `https://домен/api/health`.

## Вариант 2. Railway

1. [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo** → выбери репозиторий.
2. **Settings → Networking → Generate Domain** — получишь ссылку вида `https://flipscope-production.up.railway.app`.
3. Добавь **Volume** и смонтируй его в `/data` (чтобы данные не терялись).
4. В **Variables** задай:
   - `FLIPSCOPE_HOST=0.0.0.0`
   - `FLIPSCOPE_DATA_DIR=/data`
   - `ADMIN_PASSWORD=твой_пароль_админа`
   - `CONTACT_TELEGRAM=mironvakum`
   - `CONTACT_WHATSAPP=79169955486`
   - при желании `PUBLIC_BASE_URL=https://твой-домен` (Railway обычно определяет адрес сам).
5. Ссылку на сайт вставь в **About → Website** на GitHub.

## Вариант 3. Свой VPS / Docker

На сервере с Docker:

```bash
docker build -t flipscope .
docker run -d --name flipscope \
  -p 80:8765 \
  -v flipscope-data:/data \
  -e FLIPSCOPE_HOST=0.0.0.0 \
  -e FLIPSCOPE_DATA_DIR=/data \
  -e ADMIN_PASSWORD=твой_пароль_админа \
  -e PUBLIC_BASE_URL=https://твой-домен.ru \
  -e CONTACT_TELEGRAM=mironvakum \
  -e CONTACT_WHATSAPP=79169955486 \
  flipscope
```

Сверху — nginx как reverse proxy и бесплатный HTTPS-сертификат Let's Encrypt (certbot).  
`PUBLIC_BASE_URL=https://…` важен, чтобы cookie сессии получали флаг `Secure` и включался HSTS.

---

## Что важно знать

- **Первый запуск на чистом диске.** Сервер сам скопирует публичные данные из репозитория (`avito_live.json`, `alerts.json`, `sample_listings.json`, `queries.txt`, `settings.json`) в папку данных. Аккаунты, коды и usage создаются с нуля: первый код выдаёшь в `/admin`.
- **Пароль админа** задаётся только через переменную окружения `ADMIN_PASSWORD` на хостинге. В GitHub его быть не должно.
- **`.env` на хостинге не нужен** — все настройки задаются переменными окружения в панели хостинга. Локально `.env` остаётся как раньше.
- **Сбор объявлений** (`monitor.py` / Chrome-мост) запускается с твоего компьютера и отправляет данные на сайт; на самом хостинге Avito-парсер не крутится.
- **Проверка после деплоя:** открой `https://твой-адрес/api/health` — должно вернуться `{"ok": true, "service": "FlipScope", ...}`.
