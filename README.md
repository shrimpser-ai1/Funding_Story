# Funding Story

Сервис для сбора и хранения исторических данных funding rate с криптовалютных бирж. Собирает ставки финансирования бессрочных фьючерсов с 6 бирж через их публичные API и предоставляет REST API для анализа.

## Источники данных

| Биржа | Тип API | Частота funding |
|-------|---------|-----------------|
| Binance | REST (GET) | 8 часов |
| Bybit | REST (GET) | 8 часов |
| Deribit | REST (GET) | 8 часов |
| OKX | REST (GET) | 8 часов |
| Gate.io | REST (GET) | 8 часов |
| Hyperliquid | REST (POST) | 1 час |

Все данные получаются напрямую с бирж (100% первичные источники), без использования агрегаторов.

## Стек технологий

- **Python 3.11+**
- **FastAPI** — REST API
- **SQLAlchemy 2.0** + **aiosqlite** — ORM и асинхронная работа с БД
- **SQLite** — хранение данных
- **aiohttp** — асинхронные HTTP-запросы к API бирж
- **uvicorn** — ASGI-сервер
- **pydantic** — валидация данных
- **Docker** — контейнеризация

## Быстрый старт

### Docker (рекомендуется)

```bash
git clone https://github.com/SoSmDe/Funding_Story.git
cd Funding_Story
docker compose up -d
```

API будет доступен на `http://localhost:12006`.

### Локальная установка

```bash
git clone https://github.com/SoSmDe/Funding_Story.git
cd Funding_Story
python -m venv venv
source venv/bin/activate  # Linux/macOS
# venv\Scripts\activate   # Windows
pip install -r requirements.txt

# Создать таблицы
python main.py --migrate

# Запустить сбор данных
python main.py --collect

# Запустить API-сервер
uvicorn api:app --host 0.0.0.0 --port 12006
```

## API (порт 12006)

### Системные

| Метод | Endpoint | Описание |
|-------|----------|----------|
| GET | `/health` | Проверка состояния сервиса |
| GET | `/exchanges` | Список доступных бирж |
| GET | `/symbols` | Список символов (опционально: `?exchange=binance`) |

### Funding Rates

| Метод | Endpoint | Описание |
|-------|----------|----------|
| GET | `/funding` | Funding rates с фильтрацией по бирже, символу, дате |
| GET | `/funding/latest` | Последние rates для каждой пары биржа/символ |

### Аналитика

| Метод | Endpoint | Описание |
|-------|----------|----------|
| GET | `/funding/stats` | Статистика (avg, min, max) за период |
| GET | `/funding/history` | Агрегированная история (8h / 1d / 1w) |
| GET | `/funding/compare` | Сравнение rates между биржами для символа |

### Примеры запросов

```bash
# Последние 10 записей BTC
curl "http://localhost:12006/funding?symbol=BTC&limit=10"

# Статистика Binance за 30 дней
curl "http://localhost:12006/funding/stats?exchange=binance&days=30"

# Сравнение ETH между биржами за 7 дней
curl "http://localhost:12006/funding/compare?symbol=ETH&days=7"
```

## Документация

- [Техническое задание (TZ.md)](./TZ.md) — полное ТЗ с описанием API бирж, маппингами символов и архитектурой
- [PRD (PRD.md)](./PRD.md) — Product Requirements Document

## GitHub

https://github.com/SoSmDe/Funding_Story
