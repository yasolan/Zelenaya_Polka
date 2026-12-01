"""Модульные тесты складских остатков и ограничения корзины."""

from __future__ import annotations

from types import SimpleNamespace

from app.stock import (
    clamp_cart_qty,
    max_valid_cart_qty,
    product_is_for_sale,
    validate_cart_stock,
)


def _product(
    *,
    stock_qty: float = 10.0,
    unit: str = "кг",
    is_active: bool = True,
    name: str = "Тест-товар",
    product_id: int = 1,
):
    """Лёгкий стаб продукта с теми же методами, что у модели Product."""

    def sell_step():
        if unit in ("шт", "пучок", "г"):
            return 1.0
        return 0.5

    def sell_min():
        return sell_step()

    return SimpleNamespace(
        id=product_id,
        name=name,
        unit=unit,
        is_active=is_active,
        stock_qty=stock_qty,
        sell_step=sell_step,
        sell_min=sell_min,
    )


def test_stock_respects_inventory():
    """Таблица 5: количество в корзине не превышает остаток и шаг продажи."""
    product = _product(stock_qty=3.0, unit="кг")
    assert max_valid_cart_qty(product) == 3.0
    assert clamp_cart_qty(product, 10.0) == 3.0
    assert clamp_cart_qty(product, 2.7) == 2.5
    assert clamp_cart_qty(product, 3.0) == 3.0


def test_clamp_zero_when_empty_stock():
    product = _product(stock_qty=0.0)
    assert max_valid_cart_qty(product) == 0.0
    assert clamp_cart_qty(product, 1.0) == 0.0


def test_piece_unit_step():
    product = _product(stock_qty=5.0, unit="шт")
    assert product.sell_step() == 1.0
    assert clamp_cart_qty(product, 2.4) == 2.0
    assert clamp_cart_qty(product, 7.0) == 5.0


def test_product_is_for_sale():
    assert product_is_for_sale(_product(stock_qty=1.0, is_active=True)) is True
    assert product_is_for_sale(_product(stock_qty=1.0, is_active=False)) is False
    assert product_is_for_sale(_product(stock_qty=0.0, is_active=True)) is False
    assert product_is_for_sale(None) is False


def test_validate_cart_stock_over_limit(app_ctx, monkeypatch):
    product = _product(stock_qty=2.0, unit="кг", product_id=42)

    class _Q:
        @staticmethod
        def get(pid):
            return product if int(pid) == 42 else None

    monkeypatch.setattr("app.stock.Product", SimpleNamespace(query=_Q()))
    errors = validate_cart_stock({"42": 5.0})
    assert errors
    assert "складе" in errors[0].lower() or "2" in errors[0]
