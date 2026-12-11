# FastAPI — етап 2: читання наявної БД

API підтримує демонстраційний датасет `demo` у схемі `ecommerce`. Немає міграцій, ALTER, імпорту CSV або видалення даних. Кожне з’єднання працює у транзакції REPEATABLE READ, READ ONLY. Схема й SQL-файли збережені без зміни бізнес-формул.

## Windows: локальний запуск

Відкрий cmd у папці `mini-data-analyst/backend`:

```bat
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Відкрий `.env` у редакторі та встав свій рядок Neon після `DATABASE_URL=`. Використовуй отриманий у Neon PostgreSQL connection string із SSL. Пароль/URL не надсилай у чат, не вставляй у React і не завантажуй у GitHub. `.env` виключено з Git.

Потім:

```bat
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Відкрий http://127.0.0.1:8000/docs. `/api/health` перевіряє запуск API, `/api/ready` — підключення й наявність основних таблиць. Саме `ready`, а не `health`, має підтвердити підключення до Neon.

## Linux/macOS

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
# Fill DATABASE_URL in .env locally
.venv/bin/python -m uvicorn app.main:app --reload
```

## Підключення frontend локально

У папці `mini-data-analyst/frontend` скопіюй `.env.example` у `.env.local`. Там має бути тільки адреса API:

```text
VITE_API_URL=http://127.0.0.1:8000/api
```

У другому терміналі з папки frontend виконай `npm install`, потім `npm run dev`. Перезапусти Vite, якщо змінюєш env. Коли VITE_API_URL задана, демо читає API. При відмові API макетні дані не підставляються. Якщо змінну не задано, залишається попередній явно позначений frontend-макет. Для локального Vite також підтримується VITE_API_URL=/api: vite.config.ts проксіює /api до 127.0.0.1:8000. Цей проксі діє тільки при npm run dev, не на статичному Vercel.

Цей етап перевіряється локально, використовуючи твою хмарну БД Neon. Сайт Vercel поки не підключено до нового backend. Не задавай localhost у змінних production Vercel. Спочатку потрібно окремо розгорнути API, потім задати його HTTPS-адресу з `/api` у VITE_API_URL на Vercel, додати публічний URL frontend у FRONTEND_ORIGINS backend і перебудувати frontend. Посилання `vercel.com/course-work1/...` — панель проєкту, а не адреса frontend для CORS.

## API

- GET `/api/datasets` — демо, без вигаданої кількості доступних модулів.
- GET `/api/modules` — 8 модулів і реєстр 36 аналітичних SQL-блоків.
- GET `/api/datasets/demo/dashboard` — чотири KPI, помісячна виручка та SQL 3.2.
- GET `/api/datasets/demo/analytics/{module_id}` — результати кожного підзапиту.

Ідентифікатори модулів: conversion-funnel, abandoned-carts, traffic-sources, rfm-analysis, cohort-analysis, discount-analysis, price-margin, abc-analysis.

Запити 6.1 (інспекція схеми), 6.2 (перевірка 10 замовлень) та SELECT current_database() — діагностика, вони не відображаються як аналітичні графіки. Наявні SQL-файли завантажуються із `../analytics` під час старту. Не переносити backend без цієї папки.

## Семантика

- Виручка та середній чек: SUM/AVG orders.total_usd. Клієнти: COUNT customers, усі зареєстровані.
- Порожній orders: виручка й кількість замовлень — 0, середній чек — null (не штучний нуль).
- Графік джерел використовує 3.2 без зміни формули: виключає замовлення без пов’язаної сесії. Тому не обов’язково покриває всю виручку KPI.
- Єдиний новий часовий SQL-агрегат — помісячна SUM orders.total_usd, потрібна для головного графіка. Нових бізнес-показників не додано.
- Відсутня таблиця/колонка робить конкретний SQL-блок unavailable. Savepoint дозволяє виконати решту блоків. Помилка мережі, таймаут чи інша SQL-помилка не маскується як нестача даних.
- Це ще не повна підтримка неповних CSV: імпорту та валідації файлів немає. Оригінальні VIEW мають усі свої залежності.
- Відповіді обмежені 500 рядками, змінюється ANALYTICS_ROW_LIMIT (макс. 5000). SQL-агрегати/віконні функції виконуються над повним набором; обмежується передача результатів. Трафік і SQL-робота не обмежуються цим лімітом — для них є statement_timeout.
- На графіках максимум 30 рядків; таблиця й HTML містять отримані рядки до ліміту. Обрізання явно позначене.
- Висновки фактичні: кількість виконаних блоків/груп, без ШІ-рекомендацій. У цьому етапі KPI усередині модулів представлені у відповідних підсумкових таблицях.
- Звіт HTML із live-режиму не містить позначки «макет»; містить час відповіді API й поточні результати. Файл є статичним знімком.

## Тести та перевірка свого датасету

```bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe check_neon.py
```

Звичайні тести не потребують БД. Для інтеграційних тестів задай TEST_DATABASE_URL у середовищі термінала або локально через редактор у `.env` і виконай pytest. Вони читають твої наявні таблиці; не створюють і не змінюють дані. Порівнюють 36 відповідей API-сервісу з прямим виконанням вихідних SQL на тій самій БД. Без TEST_DATABASE_URL ці 2 тести пропускаються — це не означає перевірку датасету.

Ручна звірка в DBeaver:

```sql
SELECT COALESCE(SUM(total_usd),0) AS revenue,
       COUNT(*) AS orders,
       ROUND(AVG(total_usd),2) AS average_order_value
FROM ecommerce.orders;
SELECT COUNT(*) AS customers FROM ecommerce.customers;
```

Порівняй із `/api/datasets/demo/dashboard`. Для модулів використовуй SQL із `analytics`, номер блоку наведений у UI. Під час звірки дані не повинні змінюватися.

## Межі й доступ

API не має авторизації, за концепцією курсової. Локальний запуск слухає тільки 127.0.0.1. CORS не є авторизацією: публічний API можуть читати інші клієнти. На публічне демо слід підключати лише дозволений демонстраційний датасет; користувацькі набори не публікувати через цей read-only етап.

Не виконувати schema.sql повторно поверх наявної Neon: API потребує вже відновлених таблиць та VIEW. Після додавання .env ніяких змін структури БД не виконується.

## Фактична перевірка цього пакета

У середовищі розробки: 7 unit/API тестів пройшли, 2 інтеграційні тести пропущені через відсутність TEST_DATABASE_URL. TypeScript і production-збірка пройшли. Браузером перевірено режим API з повідомленням помилки й відсутністю підстановки макетних KPI. Наскрізне відображення справжніх даних Neon та звірку з DBeaver тут ще не виконано.
