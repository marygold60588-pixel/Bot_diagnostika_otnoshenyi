# Bot — Диагностика сценария отношений

Telegram-бот `@praktikum_otnosheniy_bot`: бесплатная диагностика, геймификация (опоры, карта, daily/quest), материалы S2.

Корневой обзор продукта: [`../README.md`](../README.md).

## Требования

- Python 3.11+
- Telegram Bot Token (`@BotFather`)

## Быстрый старт

```powershell
cd bot
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# заполните BOT_TOKEN в .env
python -m app.main
```

Не запускайте второй экземпляр, если уже крутится задача `PraktikumTelegramBot`.

## Тесты

```powershell
cd bot
.\.venv\Scripts\python.exe -m pytest
```

## Миграции (Alembic)

```powershell
cd bot
mkdir data -Force
alembic upgrade head
```

Alembic использует sync-URL `sqlite:///./data/bot.db` (`alembic.ini`).  
Приложение использует async `sqlite+aiosqlite://...` из `DATABASE_URL`.  
Для PostgreSQL: `DATABASE_URL=postgresql+asyncpg://user:pass@host/dbname`.

## Конфигурация (`.env`)

Шаблон: [`.env.example`](.env.example). Файл `.env` в git не входит.

| Переменная | Назначение |
|------------|------------|
| `BOT_TOKEN` | токен Telegram-бота |
| `ADMIN_IDS` | Telegram user id администраторов |
| `DATABASE_URL` | SQLite по умолчанию |
| `PRACTICUM_PRICE` | 3900 |
| `DISCOUNT_MAX` | 400 |
| `PRICE_FLOOR` | 3500 |
| `PRODAMUS_*` | оплата (S3, placeholders) |

## Автозапуск Windows

| Скрипт | Назначение |
|--------|------------|
| `deploy/install_autostart.ps1` | задача `PraktikumTelegramBot` (AtStartup, SYSTEM) |
| `deploy/start_bot.ps1` | один экземпляр `python -u -m app.main` |
| `deploy/stop_bot.ps1` | остановка только этого бота |

Логи: `logs/bot_service.log`, `logs/bot_stdout.log`, `logs/bot_stderr.log`.

## Структура

```
bot/
  app/
    handlers/      # start, test, s2, engagement
    services/      # scoring, opory, map, home, payment stub, ...
    texts/         # copy экранов
    db/            # models, session
  tests/
  migrations/
  deploy/          # Windows Task Scheduler
  data/            # SQLite (локально, не в git)
```

## Этапы

- **S1:** FREE-диагностика, scoring, 5 сценариев, прогресс в БД
- **S2:** материалы F10–F13, engagement (daily, quest)
- **S3:** оплата Продамус, PAID P00–P05
- **S4:** achievements, surprises, PDF, ALUMNI
