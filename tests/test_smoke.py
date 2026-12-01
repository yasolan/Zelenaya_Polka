"""Дымовой набор: минимальный контроль публичных маршрутов и входа."""

from __future__ import annotations

from tests.conftest import login, logout

PUBLIC_ROUTES = (
    "/",
    "/catalog",
    "/cart",
    "/delivery",
    "/orders/track",
    "/auth/login",
)


def test_smoke_public_routes(client):
    for path in PUBLIC_ROUTES:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} → {resp.status_code}"


def test_smoke_demo_logins(client):
    for username, password in (
        ("user1", "user1"),
        ("user2", "user2"),
        ("user3", "user3"),
        ("admin", "admin"),
    ):
        resp = login(client, username, password)
        assert resp.status_code in (302, 303), f"login failed for {username}"
        logout(client)


def test_smoke_staff_panels_after_login(client):
    login(client, "admin", "admin")
    for path in ("/admin/", "/admin/products", "/picker/", "/courier/"):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} → {resp.status_code}"
    logout(client)
