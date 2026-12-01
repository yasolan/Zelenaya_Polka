"""Интеграционные HTTP-тесты через Flask test_client."""

from __future__ import annotations

from tests.conftest import login, logout


def test_index_ok(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Зелёная полка".encode("utf-8") in resp.data


def test_catalog_ok(client):
    resp = client.get("/catalog")
    assert resp.status_code == 200


def test_delivery_zone_ok(client):
    resp = client.get("/delivery")
    assert resp.status_code == 200


def test_login_page_ok(client):
    resp = client.get("/auth/login")
    assert resp.status_code == 200
    assert b"login" in resp.data.lower() or "Войти".encode("utf-8") in resp.data


def test_protected_admin_redirects(client):
    """Таблица 4: анонимный доступ к /admin/ → редирект на вход."""
    resp = client.get("/admin/")
    assert resp.status_code in (302, 401)
    location = resp.headers.get("Location", "")
    assert "/auth/login" in location


def test_protected_courier_redirects(client):
    resp = client.get("/courier/")
    assert resp.status_code in (302, 401)
    assert "/auth/login" in resp.headers.get("Location", "")


def test_protected_picker_redirects(client):
    resp = client.get("/picker/")
    assert resp.status_code in (302, 401)
    assert "/auth/login" in resp.headers.get("Location", "")


def test_admin_can_open_dashboard(client):
    login(client, "admin", "admin")
    resp = client.get("/admin/")
    assert resp.status_code == 200
    logout(client)


def test_track_page_ok(client):
    resp = client.get("/orders/track")
    assert resp.status_code == 200


def test_track_shows_order(client, app):
    """Таблица 2: по известному публичному коду отображается заказ (роль admin)."""
    with app.app_context():
        from app.models import Order

        order = Order.query.first()
        assert order is not None
        code = order.public_code

    login(client, "admin", "admin")
    resp = client.get(f"/orders/track?code={code}")
    assert resp.status_code == 200
    assert code.encode("utf-8") in resp.data
    assert b"track-order-panel" in resp.data or "Текущий статус".encode("utf-8") in resp.data
    logout(client)


def test_track_unknown_code(client):
    login(client, "admin", "admin")
    resp = client.get("/orders/track?code=ZP-000000")
    assert resp.status_code == 200
    assert b"track-order-panel" not in resp.data
    logout(client)


def test_checkout_rejects_outside_zone(client, app):
    """Таблица 3: оформление с точкой вне зоны не создаёт заказ."""
    with app.app_context():
        from app.models import Order, Product
        from app.stock import product_is_for_sale

        before = Order.query.count()
        product = next(p for p in Product.query.all() if product_is_for_sale(p))
        pid = product.id
        stock_before = float(product.stock_qty)

    client.post(
        f"/cart/item/{pid}",
        json={"action": "add"},
        content_type="application/json",
    )
    resp = client.post(
        "/checkout",
        data={
            "customer_name": "Тест Покупатель",
            "phone": "+7 900 111-22-33",
            "address": "г. Вологда, ул. Вне зоны, 1",
            "delivery_lat": "60.5",
            "delivery_lon": "40.5",
            "comment": "",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    body = resp.data.decode("utf-8", errors="ignore")
    assert "вне зоны" in body.lower() or "зоны доставки" in body.lower()

    with app.app_context():
        from app.models import Order, Product

        assert Order.query.count() == before
        product = Product.query.get(pid)
        assert float(product.stock_qty) == stock_before


def test_checkout_creates_order_in_zone(client, app):
    """Таблица 1 (серверная часть): точка в зоне → заказ с кодом ZP-…"""
    with app.app_context():
        from app.delivery_map_data import load_map_data
        from app.models import Order, Product
        from app.stock import product_is_for_sale

        zone = load_map_data().get("zone") or []
        assert zone, "ожидается полигон зоны доставки"
        lon = sum(p[0] for p in zone) / len(zone)
        lat = sum(p[1] for p in zone) / len(zone)
        before = Order.query.count()
        product = next(p for p in Product.query.all() if product_is_for_sale(p))
        pid = product.id

    client.post(
        f"/cart/item/{pid}",
        json={"action": "add"},
        content_type="application/json",
    )
    resp = client.post(
        "/checkout",
        data={
            "customer_name": "Иван Тестов",
            "phone": "+7 900 222-33-44",
            "address": "г. Вологда, ул. Тестовая, 1",
            "delivery_lat": str(lat),
            "delivery_lon": str(lon),
            "comment": "автотест",
        },
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)
    location = resp.headers.get("Location", "")
    assert "/orders/track" in location
    assert "ZP-" in location

    with app.app_context():
        from app.models import Order

        assert Order.query.count() == before + 1
