# Техническое задание: Расширение Funding_story

**Дата**: 2026-01-30
**Статус**: Черновик
**Версия**: 1.0

---

## 1. Цель

Расширить систему сбора funding rates:
- Добавить 2 новые биржи: **Gate.io**, **Hyperliquid**
- **OKX исключена** — API не предоставляет историю funding rates (только текущие данные)
- Расширить список символов: добавить **DOGE, AVAX, LINK, DOT, MATIC, ADA, ATOM**
- Сохранить совместимость с существующей архитектурой (BaseExchange, aiosqlite + raw SQL, UPSERT, async generators)

---

## 2. Текущая архитектура (справка)

### Поддерживаемые биржи
| Биржа | Rate Limit | Batch Size | Пагинация |
|-------|-----------|-----------|-----------|
| Binance | 1.5 req/s | 1000 | Forward (start_time++) |
| Bybit | 8.0 req/s | 200 | Backward (end_time--) |
| Deribit | 5.0 req/s | 744 | 31-day windows |

### Текущие символы
`BTC, ETH, SOL, XRP, BNB`

### Паттерн BaseExchange
Каждая биржа реализует:
- `fetch_funding_history(symbol, start_time, end_time)` — один batch
- `fetch_all_funding_history(symbol, start_time, end_time)` — async generator с пагинацией
- Rate limiting через `_respect_rate_limit()` (monotonic timing)
- Retry с exponential backoff (3 попытки, 60s на 429) в методе `_request()`
- Возвращает `FundingRecord(symbol, symbol_native, funding_rate, funding_time, mark_price)`
- `FundingRecord` — обычный класс (не dataclass), с методом `to_dict(exchange)`

---

## 3. Новые биржи

### 3.1 OKX

**API endpoint**:
```
GET https://www.okx.com/api/v5/public/funding-rate-history
```

**Параметры запроса**:
| Параметр | Тип | Описание |
|----------|-----|----------|
| instId | string | Инструмент, напр. `BTC-USDT-SWAP` |
| before | string | Пагинация — timestamp до (мс) |
| after | string | Пагинация — timestamp после (мс) |
| limit | string | Макс. записей (по умолчанию 100) |

**Rate limits**: 20 req/2s → **10.0 req/s** (консервативно: **5.0 req/s**)

**Batch size**: **100** записей на запрос

**Формат ответа**:
```json
{
  "code": "0",
  "data": [
    {
      "instId": "BTC-USDT-SWAP",
      "fundingRate": "0.0001",
      "fundingTime": "1597026383085",
      "realizedRate": "0.0001"
    }
  ]
}
```

**Пагинация**: Backward — использовать `before` = минимальный `fundingTime` из текущего batch. Пустой `data` = конец.

**Маппинг символов**: `BTC` → `BTC-USDT-SWAP`, `ETH` → `ETH-USDT-SWAP`, и т.д.

**Особенности**:
- Данные доступны с ~2020-08
- Нет mark_price в этом endpoint (поле `mark_price` = `None`)
- Частота funding: 8 часов (как у Binance/Bybit)

---

### 3.2 Gate.io

**API endpoint**:
```
GET https://api.gateio.ws/api/v4/futures/usdt/funding_rate
```

**Параметры запроса**:
| Параметр | Тип | Описание |
|----------|-----|----------|
| contract | string | Контракт, напр. `BTC_USDT` |
| limit | int | Макс. записей (по умолчанию 100, макс. 1000) |
| from | int | Unix timestamp начала (секунды) — для time-based пагинации |
| to | int | Unix timestamp конца (секунды) |

**Rate limits**: 200 req/10s → **20.0 req/s** (консервативно: **10.0 req/s**)

**Batch size**: **1000** записей на запрос

**Формат ответа**:
```json
[
  {
    "t": 1597026383,
    "r": "0.0001"
  }
]
```

**Пагинация**: Time-based — использовать `from`/`to` параметры (Unix timestamp, секунды). Пустой массив = конец.

**Маппинг символов**: `BTC` → `BTC_USDT`, `ETH` → `ETH_USDT`, и т.д.

**Особенности**:
- Timestamp в **секундах** (не миллисекундах) — нужна конвертация ×1000
- Нет mark_price (поле `mark_price` = `None`)
- Фильтрация по времени через `from`/`to` параметры запроса
- Данные доступны с ~2020-06
- Частота funding: 8 часов

---

### 3.3 Hyperliquid

**API endpoint**:
```
POST https://api.hyperliquid.xyz/info
```

**Тело запроса**:
```json
{
  "type": "fundingHistory",
  "coin": "BTC",
  "startTime": 1609459200000
}
```

**Rate limits**: 1200 req/min → **20.0 req/s** (консервативно: **10.0 req/s**)

**Batch size**: **500** записей на запрос (hardcoded на стороне API)

**Формат ответа**:
```json
[
  {
    "coin": "BTC",
    "fundingRate": "0.0001",
    "premium": "0.0002",
    "time": 1609459200000
  }
]
```

**Пагинация**: Forward — использовать `startTime` = максимальный `time` из текущего batch + 1. Менее 500 записей = конец.

**Маппинг символов**: `BTC` → `BTC`, `ETH` → `ETH` (используются тикеры без пары)

**Особенности**:
- POST-запросы вместо GET
- Нет API key (публичный endpoint)
- Нет mark_price (поле `mark_price` = `None`)
- Данные доступны с ~2023-02
- Частота funding: **1 час** (не 8 часов!) — значительно больше записей
- Нужно переопределить `_make_request()` для POST или добавить параметр `method` в BaseExchange

---

## 4. Новые символы

### Расширенный список
К текущим `BTC, ETH, SOL, XRP, BNB` добавить:

| Символ | Binance | Bybit | Deribit | OKX | Gate.io | Hyperliquid |
|--------|---------|-------|---------|-----|---------|-------------|
| DOGE | DOGEUSDT | DOGEUSDT | — | DOGE-USDT-SWAP | DOGE_USDT | DOGE |
| AVAX | AVAXUSDT | AVAXUSDT | — | AVAX-USDT-SWAP | AVAX_USDT | AVAX |
| LINK | LINKUSDT | LINKUSDT | — | LINK-USDT-SWAP | LINK_USDT | LINK |
| DOT | DOTUSDT | DOTUSDT | — | DOT-USDT-SWAP | DOT_USDT | DOT |
| MATIC | MATICUSDT | MATICUSDT | — | MATIC-USDT-SWAP | MATIC_USDT | MATIC |
| ADA | ADAUSDT | ADAUSDT | — | ADA-USDT-SWAP | ADA_USDT | ADA |
| ATOM | ATOMUSDT | ATOMUSDT | — | ATOM-USDT-SWAP | ATOM_USDT | ATOM |

**Примечания**:
- Deribit поддерживает только BTC и ETH perpetuals — новые символы не добавляются
- MATIC может быть переименован в POL на некоторых биржах — проверить актуальное имя при реализации
- Доступность символов зависит от даты листинга на бирже — resume-логика обрабатывает это автоматически

---

## 5. Изменения в файлах

### 5.1 `funding_collector/config/settings.py`

**Обновить `SYMBOLS`**:
```python
SYMBOLS = [
    "BTC", "ETH", "SOL", "XRP", "BNB",
    "DOGE", "AVAX", "LINK", "DOT", "MATIC", "ADA", "ATOM",
]
```

**Обновить `SYMBOL_MAPPING`** — добавить маппинги для всех 6 бирж:
```python
SYMBOL_MAPPING = {
    "binance": {s: f"{s}USDT" for s in SYMBOLS},
    "bybit":   {s: f"{s}USDT" for s in SYMBOLS},
    "deribit": {"BTC": "BTC-PERPETUAL", "ETH": "ETH-PERPETUAL"},
    "okx":     {s: f"{s}-USDT-SWAP" for s in SYMBOLS},
    "gateio":  {s: f"{s}_USDT" for s in SYMBOLS},
    "hyperliquid": {s: s for s in SYMBOLS},
}
```

**Обновить `RATE_LIMITS`**:
```python
RATE_LIMITS = {
    "binance": 1.5,
    "bybit": 8.0,
    "deribit": 5.0,
    "okx": 5.0,       # 20 req/2s = 10/s, conservative
    "gateio": 10.0,
    "hyperliquid": 10.0,
}
```

**Обновить `BATCH_LIMITS`**:
```python
BATCH_LIMITS = {
    "binance": 1000,
    "bybit": 200,
    "deribit": 744,
    "okx": 100,
    "gateio": 1000,
    "hyperliquid": 500,
}
```

**Добавить `START_DATES` по биржам** (опционально):
```python
EXCHANGE_START_DATES = {
    "binance": "2020-01-01",
    "bybit": "2020-03-01",
    "deribit": "2020-01-01",
    "okx": "2020-08-01",
    "gateio": "2020-06-01",
    "hyperliquid": "2023-02-01",
}
```

### 5.2 Новые файлы бирж

Создать в `funding_collector/exchanges/`:

| Файл | Класс | Наследует |
|------|-------|-----------|
| `okx.py` | `OKXExchange` | `BaseExchange` |
| `gateio.py` | `GateIOExchange` | `BaseExchange` |
| `hyperliquid.py` | `HyperliquidExchange` | `BaseExchange` |

Каждый реализует:
- `fetch_funding_history()` — batch fetch
- `fetch_all_funding_history()` — async generator с пагинацией
- Маппинг ответа API → `FundingRecord`

### 5.3 `funding_collector/exchanges/__init__.py`

Добавить импорты и регистрацию новых классов.

### 5.4 Коллектор / main.py

Обновить список бирж для сбора — должно подхватиться автоматически если используется реестр из `__init__.py`.

---

## 6. Технические нюансы

### 6.1 BaseExchange: поддержка POST-запросов
Текущий `_request()` использует `session.get()`. Для Hyperliquid нужен POST.

**Варианты**:
- **(A)** Добавить параметр `method="GET"` в `_request()` — минимальное изменение
- **(B)** Переопределить `_request()` в `HyperliquidExchange` — без изменений в base

**Рекомендация**: Вариант **(A)** — одна строка в base, чистый интерфейс.

### 6.2 Gate.io: time-based пагинация через `from`/`to`
Gate.io использует `from`/`to` Unix timestamp (в секундах) для фильтрации.

Нужно в `fetch_all_funding_history()` реализовать цикл:
```
current_from = start_time // 1000  # мс → секунды
while True:
    data = fetch(from=current_from, to=end_time // 1000, limit=1000)
    if not data: break
    yield records
    current_from = max(r['t'] for r in data) + 1
```

### 6.3 Hyperliquid: 1-часовой funding
Hyperliquid публикует funding rate каждый час (не 8 часов). Это:
- ~8× больше записей на символ
- Не влияет на схему БД (funding_time просто будет чаще)
- Валидация MAX_FUNDING_RATE может потребовать пересмотра (часовые ставки меньше)

### 6.4 Timestamps
| Биржа | Формат | Конвертация |
|-------|--------|-------------|
| Binance | мс (int) | Без конвертации |
| Bybit | мс (int) | Без конвертации |
| Deribit | мс (int) | Без конвертации |
| OKX | мс (string) | `int(value)` |
| Gate.io | секунды (int) | `value * 1000` |
| Hyperliquid | мс (int) | Без конвертации |

### 6.5 Отсутствие mark_price
OKX, Gate.io и Hyperliquid не возвращают mark_price в endpoint'ах funding history. Поле `mark_price` = `None`. Текущая схема уже допускает NULL для этого поля.

---

## 7. Оценка объёма данных

| Биржа | Символов | С даты | Freq | Записей (прим.) |
|-------|----------|--------|------|-----------------|
| Binance | 12 | 2020-01 | 8h | ~79,000 |
| Bybit | 12 | 2020-03 | 8h | ~76,000 |
| Deribit | 2 | 2020-01 | 8h | ~13,000 |
| OKX | 12 | 2020-08 | 8h | ~72,000 |
| Gate.io | 12 | 2020-06 | 8h | ~74,000 |
| Hyperliquid | 12 | 2023-02 | 1h | ~315,000 |
| **Итого** | | | | **~629,000** |

Текущий объём (3 биржи × 5 символов) ≈ 50K записей.
После расширения: ≈ 630K записей — рост ~12×.

SQLite без проблем обрабатывает такой объём.

---

## 8. Порядок реализации

1. **settings.py** — обновить символы, маппинги, rate limits, batch limits
2. **BaseExchange** — добавить поддержку POST-запросов (параметр `method`)
3. **okx.py** — реализовать `OKXExchange`
4. **gateio.py** — реализовать `GateIOExchange`
5. **hyperliquid.py** — реализовать `HyperliquidExchange`
6. **`__init__.py`** — зарегистрировать новые биржи
7. **Тестирование** — проверить сбор данных по каждой новой бирже отдельно
8. **Полный сбор** — запустить полный цикл сбора

---

## 9. Риски и ограничения

| Риск | Вероятность | Митигация |
|------|-------------|-----------|
| API endpoints изменятся | Средняя | Проверить актуальную документацию перед реализацией |
| MATIC переименован в POL | Высокая | Проверить тикер на каждой бирже |
| Rate limit на OKX строже | Низкая | Начать с консервативного 5 req/s |
| Gate.io блокирует по GEO | Средняя | Проверить доступность, возможно нужен VPN |
| Hyperliquid меняет API | Низкая | API стабилен, нет версионирования |
| SQLite lock при параллельном сборе | Низкая | Текущая архитектура последовательна по биржам |

---

## 10. Вне скоупа (не входит в эту итерацию)

- Миграция на PostgreSQL
- Параллельный сбор с нескольких бирж одновременно
- WebSocket подписки на real-time funding
- Дополнительные данные (open interest, volume)
- UI/Dashboard для визуализации
