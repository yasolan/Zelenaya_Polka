# Подробный разбор кода ИС «Зелёная полка»

Документ для защиты / подготовки: что делает каждый модуль и каждый автотест.

---

## Общая схема

```
Браузер (HTML/CSS/JS)
        ↕ HTTP
Flask (blueprints = маршруты)
        ↕
Сервисы: cart, stock, geo, orders_service
        ↕
SQLAlchemy models → SQLite
```

Запуск: `python run.py` → `create_app()` → сайт на порту 5000.

Тесты: `pytest tests --ignore=tests/e2e -v`

---

## 1. Корневые файлы

### `run.py`
Точка входа. Вызывает `create_app()`, при прямом запуске поднимает встроенный сервер Flask (`debug=True`, порт 5000).

### `config.py`
Конфиг приложения:
- `SECRET_KEY` — подпись cookie-сессии;
- `SQLALCHEMY_DATABASE_URI` — путь к SQLite (или `DATABASE_URL` из окружения);
- `DGIS_MAP_WIDGET_URL` — виджет 2ГИС с полигоном зоны;
- `DISPLAY_TIMEZONE` — показ времени (Europe/Minsk);
- `SITE_PUBLIC_URL` — публичный URL (для абсолютных ссылок / E2E).

### `requirements.txt`
Зависимости: Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, tzdata, pytest, selenium.

### `pytest.ini`
Настройки pytest: искать тесты в `tests/`, функции `test_*`.

---

## 2. Фабрика приложения — `app/__init__.py`

Функция `create_app(config_class=Config)`:

1. Создаёт `Flask(__name__)`, подгружает конфиг.
2. Инициализирует `db` и `login_manager`.
3. `user_loader` — по id из сессии достаёт `User` из БД.
4. Регистрирует blueprints:
   - `shop` — `/`
   - `orders` — `/orders`
   - `admin` — `/admin`
   - `courier` — `/courier`
   - `auth` — `/auth`
   - `account`
   - `picker`
5. `context_processor` — в каждый шаблон подставляет:
   - `nav` (какие иконки меню видны по роли);
   - `cart_count`, `cart_quantities`, категории каталога.
6. Jinja-фильтры: `minsk_time`, `qty_format`.
7. В `app_context`: `db.create_all()`, лёгкая миграция `ensure_schema()`, сиды каталога и пользователей.

Итог: один вызов `create_app()` даёт готовое приложение с БД и демо-данными.

### `app/extensions.py`
Глобальные объекты без привязки к app: `db = SQLAlchemy()`, `login_manager = LoginManager()` (`login_view = "auth.login"`).

---

## 3. Модели — `app/models.py`

### Константы
- `USER_ROLES`: `user`, `picker`, `courier`, `admin`
- `ORDER_STATUSES`: цепочка от `new` до `delivered` + `cancelled`
- `COURIER_ASSIGNABLE_STATUSES` — на каких статусах можно назначить курьера

### `Product`
Товар витрины: имя, описание, цена, единица (`кг`/`шт`/…), категория, картинка, `is_active` (стоп-лист), `stock_qty`.

Методы:
- `sell_step()` / `sell_min()` — шаг продажи (0.5 кг или 1 шт);
- `is_for_sale()` — активен и есть минимальный остаток;
- `max_order_qty()` — делегирует в `stock.max_valid_cart_qty`.

### `Order`
Заголовок заказа: `public_code` (ZP-######), ФИО, телефон, адрес, подъезд/этаж/кв, `delivery_lat`/`lon`, статус, связи с курьером и пользователем, даты.

Связи: `items`, `status_history`, `courier`, `customer`.

Методы: `status_label()`, `total()`, `status_was_reached()`, `delivery_summary()`, таймер ETA курьера (30 мин после `on_the_way`).

### `OrderItem`
Строка заказа: товар, количество, **цена на момент оформления** (`price_at_order` — не меняется, если потом прайс изменили).

### `OrderStatusEvent`
Запись в журнале: какой статус, когда, заметка. Нужна для таймлайна на странице трекинга.

### `User` (+ `UserMixin`)
Логин, хеш пароля (`werkzeug`), роль, телефон, опционально `courier_id`.  
`set_password` / `check_password`.

### `UserAddress`
Сохранённые адреса покупателя (для checkout).

### `Courier`
Справочник курьеров (имя, телефон); заказы ссылаются на него.

---

## 4. Бизнес-логика (не маршруты)

### `app/cart.py` — корзина в сессии
Корзина **не в БД**, а в cookie-сессии Flask:

| Функция | Действие |
|---------|----------|
| `get_cart()` | `session["cart"]` = `{ "12": 1.5, ... }` |
| `add_to_cart` | прибавить qty |
| `set_cart_item` | поставить qty (0 → удалить) |
| `clear_cart` | очистить после заказа |
| `cart_count` | сумма количеств для бейджа |
| `normalize_product_qty` | округлить к шагу продажи |

### `app/stock.py` — склад
| Функция | Смысл |
|---------|--------|
| `product_is_for_sale` | можно ли показывать/класть в корзину |
| `max_valid_cart_qty` | максимум с учётом остатка и шага |
| `clamp_cart_qty` | нормализовать + обрезать по лимиту |
| `sanitize_session_cart` | подтянуть корзину после правок админа |
| `validate_cart_stock` | список ошибок перед оформлением |
| `deduct_stock_for_order` | списать при создании заказа |
| `restore_stock_for_order` | вернуть при отмене |

Пример: остаток 3 кг, шаг 0.5 → в корзину максимум 3.0; запрос 10 → станет 3.0; 2.7 → 2.5.

### `app/geo.py` — точка в полигоне
Алгоритм **ray casting**: луч вправо от точки, считаем пересечения рёбер контура; нечётное число → внутри.

- `point_in_ring(lon, lat, ring)` — ядро;
- `point_in_delivery_zone` — обёртка (пустой zone → «разрешить всем», чтобы не ломать стенд без карты).

Проверка на **сервере** при POST `/checkout`, не только в браузере.

### `app/delivery_map_data.py`
Достаёт из URL виджета 2ГИС полигон и точки магазинов (decode base64/zlib → JSON). Кэш/фолбэк: `static/data/delivery-map.json`. `load_map_data()` отдаёт `{center, zone, stores}` в шаблоны и JS.

### `app/orders_service.py`
| Функция | Действие |
|---------|----------|
| `generate_public_code` | `ZP-` + 6 цифр, уникальность в БД |
| `create_order` | валидация склада → Order → OrderItems → списание → событие `new` → commit |
| `advance_status` | смена статуса + запись в журнал; при `cancelled` — возврат склада |
| `assign_courier` | привязать курьера без смены статуса (если статус позволяет) |

### `app/auth_utils.py`
- `roles_required("admin", ...)` — сначала login, потом проверка роли, иначе 403;
- `nav_visibility()` — флаги для меню в `base.html`.

### `app/catalog_data.py`
Статический список категорий и товаров (сиды / синхронизация в БД).

### `app/seed.py` / `app/seed_users.py`
При пустой БД — товары, курьеры, демо-заказ. Всегда — upsert каталога и учёток:

| Логин | Роль |
|-------|------|
| user1 | покупатель |
| user2 | сборщик |
| user3 | курьер |
| admin | администратор |

### `app/db_migrate.py`
Лёгкое добавление столбцов без Alembic (учебный стенд).

### `app/timezone_util.py`
UTC в БД → отображение в нужном поясе; `utc_iso_z` для JS-таймера курьера.

---

## 5. Blueprints (маршруты)

### `blueprints/shop.py` — витрина
| Маршрут | Назначение |
|---------|------------|
| `GET /` | Главная: превью по категориям |
| `GET /catalog` | Каталог + фильтр `?category=` |
| `GET /product/<id>` | Карточка |
| `POST /cart/add/<id>` | Добавить (форма, с редиректом) |
| `POST /cart/item/<id>` | JSON API для кнопок на карточке (+/−) |
| `GET /cart` | Корзина |
| `POST /cart/update` | Пересчёт qty из формы |
| `GET/POST /checkout` | Оформление: имя, телефон, адрес, lat/lon; проверка зоны и склада; `create_order`; редирект на трек |
| `GET /delivery` | Карта зоны (без оформления) |

На checkout при ошибке зоны — flash «вне зоны…», заказ не создаётся.

### `blueprints/orders.py` — трекинг
`GET /orders/track?code=ZP-…`  
`_order_for_view` — кто может видеть заказ (сейчас нужна авторизация; staff видит любой, user — свой). Шаблон показывает статус, таймлайн, состав.

### `blueprints/auth.py`
- POST логин → `login_user`, редирект в домашнюю панель роли;
- logout → на главную.

### `blueprints/admin.py`
Только `roles_required("admin")`:
- список заказов, смена статуса, назначение курьера;
- CRUD/правка товаров, остатки, toggle `is_active` (стоп-лист).

### `blueprints/picker.py`
Сборщик (и admin): очередь на комплектацию, допустимые переходы статусов.

### `blueprints/courier.py`
Курьер (и admin): свои доставки, «в пути» / «доставлен».

### `blueprints/account.py`
Покупатель: сохранённые адреса.

---

## 6. Клиентская часть

### Шаблоны `app/templates/`
- `base.html` — шапка, меню по `nav`, flash, подключение JS;
- `shop/*` — главная, каталог, корзина, checkout, доставка;
- `orders/track.html` — мониторинг;
- `admin/*`, `picker/*`, `courier/*`, `auth/login.html`;
- `macros/` — карточка товара, иконки, список заказов.

### JS `app/static/js/`
| Файл | Задача |
|------|--------|
| `card-cart.js` | Кнопки «в корзину» / +/− без перезагрузки → `/cart/item/<id>` |
| `delivery-map.js` | Leaflet: полигон, клик → скрытые `delivery_lat`/`lon` + адрес |
| `courier-eta.js` | Обратный отсчёт до ETA |
| `flash-messages.js` | Автоскрытие уведомлений |
| `saved-address.js` | Подстановка сохранённого адреса на checkout |

### CSS
`style.css` — палитра «зелёной» витрины, сетка карточек, панели персонала.

---

## 7. Жизненный цикл заказа

```
new → confirmed → picking → assigned → on_the_way → delivered
                                              ↘ cancelled (возврат склада)
```

1. Покупатель набирает корзину (clamp по складу).
2. Checkout: сервер проверяет зону + склад → `create_order` → код `ZP-…`.
3. Админ/сборщик двигают статусы.
4. Админ назначает курьера.
5. Курьер: в пути → доставлен.
6. Трекинг показывает текущий статус и историю событий.

---

## 8. Автотесты — подробно

### Зачем слои
| Уровень | Файл | Без чего работает |
|---------|------|-------------------|
| Модульный | `test_geo`, `test_stock` | Без HTTP / почти без БД |
| Интеграционный | `test_app_pytest` | Flask `test_client` + временная БД |
| Дымовой | `test_smoke` | «сайт не упал» |
| E2E | `e2e/test_selenium_ui` | Живой сервер + браузер |

---

### `tests/conftest.py` — общие фикстуры

**`TestConfig`** — тестовый конфиг: `TESTING=True`, свой `SECRET_KEY`.

**`app` (fixture)**  
1. Создаёт временный файл SQLite.  
2. `create_app` с URI на этот файл → поднимаются таблицы и сиды.  
3. `yield` приложения тестам.  
4. После теста закрывает соединение и удаляет файл.  
Так тесты **не портят** боевой `zelenaya_polka.db`.

**`client`** — `app.test_client()`: делает GET/POST без реального браузера и порта.

**`app_ctx`** — контекст приложения (нужен, чтобы дергать `Model.query`).

**`login` / `logout`** — хелперы POST на `/auth/login` и GET logout.

---

### `tests/test_geo.py` — геозона (5 тестов)

Фиксированный квадрат `SQUARE` вокруг (0,0) — не нужна реальная карта Вологды.

| Тест | Что проверяет |
|------|----------------|
| `test_point_in_ring_inside` | (0,0) внутри квадрата → True |
| `test_point_in_ring_outside` | (2,2) снаружи → False |
| `test_geo_point_outside_zone` | обёртка зоны: точки вне контура → False (кейс таблицы 3 курсовой) |
| `test_geo_point_inside_zone` | точки внутри → True |
| `test_empty_zone_allows_all` | `None` / `[]` → True (безопасный дефолт) |

Связь с ТЗ: заказ вне полигона не должен приниматься — сначала проверяем сам алгоритм.

---

### `tests/test_stock.py` — склад (5 тестов)

Вместо реальной модели — **стаб** `_product()` (`SimpleNamespace` с теми же методами `sell_step`/`sell_min`).

| Тест | Что проверяет |
|------|----------------|
| `test_stock_respects_inventory` | остаток 3 кг: max=3; 10→3; 2.7→2.5; 3→3 (таблица 5) |
| `test_clamp_zero_when_empty_stock` | stock=0 → в корзину 0 |
| `test_piece_unit_step` | unit=`шт`, шаг 1: 2.4→2, 7 при остатке 5→5 |
| `test_product_is_for_sale` | активен+остаток / стоп-лист / ноль / None |
| `test_validate_cart_stock_over_limit` | через monkeypatch подменяет `Product.query`; корзина 5 при остатке 2 → список ошибок с текстом про склад |

---

### `tests/test_app_pytest.py` — HTTP / интеграция (13 тестов)

Идёт через реальные маршруты и сиды.

**Публичные страницы**
- `test_index_ok` — `/` = 200 и есть «Зелёная полка»
- `test_catalog_ok`, `test_delivery_zone_ok`, `test_login_page_ok`, `test_track_page_ok`

**Безопасность ролей (таблица 4)**
- `test_protected_admin_redirects` — аноним на `/admin/` → 302 на `/auth/login`
- то же для `/courier/`, `/picker/`
- `test_admin_can_open_dashboard` — после login admin панель открывается (200)

**Трекинг (таблица 2)**
- `test_track_shows_order` — берёт код демо-заказа из БД, логинится admin, `?code=` → в HTML есть код и блок статуса
- `test_track_unknown_code` — `ZP-000000` → нет панели заказа

**Checkout / зона (таблицы 1 и 3)**
- `test_checkout_rejects_outside_zone`  
  1) кладёт товар в корзину через JSON API;  
  2) POST checkout с lat/lon далеко от Вологды;  
  3) в ответе текст про зону;  
  4) число заказов не выросло;  
  5) `stock_qty` не изменился.
- `test_checkout_creates_order_in_zone`  
  1) считает «центр» полигона из `load_map_data()`;  
  2) POST checkout с этими координатами;  
  3) редирект на `/orders/track` с `ZP-` в URL;  
  4) заказов стало на 1 больше.

---

### `tests/test_smoke.py` — дым (3 теста)

| Тест | Смысл |
|------|--------|
| `test_smoke_public_routes` | все публичные URL отдают 200 |
| `test_smoke_demo_logins` | user1/2/3 и admin логинятся (редирект 302) |
| `test_smoke_staff_panels_after_login` | admin открывает admin/products/picker/courier |

Быстрый «перед защитой» контроль, что стенд не развален.

---

### `tests/e2e/test_selenium_ui.py`

Запускается **отдельно**, нужен живой сервер и `SITE_PUBLIC_URL`.  
Headless Edge/Chrome открывает главную и каталог.  
Не входит в обычный прогон `pytest tests --ignore=tests/e2e`.

---

## 9. Как рассказывать на защите (связка «требование → код → тест»)

| Требование из ТЗ | Где в коде | Какой тест |
|------------------|------------|------------|
| Не принять адрес вне зоны | `geo.py` + проверка в `shop.checkout` | `test_geo_point_outside_zone`, `test_checkout_rejects_outside_zone` |
| Не заказать больше остатка | `stock.clamp_*`, `validate_cart_stock` | `test_stock_respects_inventory` |
| Закрытый admin | `roles_required` + LoginManager | `test_protected_admin_redirects` |
| Код ZP и трекинг | `orders_service.generate_public_code`, `orders.track` | `test_checkout_creates_order_in_zone`, `test_track_shows_order` |
| Роли персонала | blueprints admin/picker/courier | smoke + redirect-тесты |

---

## 10. Команды

```bash
# приложение
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py

# автотесты без браузера
pytest tests --ignore=tests/e2e -v

# покрытие
coverage run -m pytest tests --ignore=tests/e2e -q
coverage report --include='app/*'

# E2E (сервер уже запущен)
SITE_PUBLIC_URL=http://127.0.0.1:5000 pytest tests/e2e -v
```
