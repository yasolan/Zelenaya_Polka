"""Модульные тесты проверки точки в зоне доставки."""

from app.geo import point_in_delivery_zone, point_in_ring

# Простой замкнутый квадрат вокруг (0, 0)
SQUARE = [
    [-1.0, -1.0],
    [1.0, -1.0],
    [1.0, 1.0],
    [-1.0, 1.0],
    [-1.0, -1.0],
]


def test_point_in_ring_inside():
    assert point_in_ring(0.0, 0.0, SQUARE) is True


def test_point_in_ring_outside():
    assert point_in_ring(2.0, 2.0, SQUARE) is False


def test_geo_point_outside_zone():
    """Таблица 3: точка за пределами полигона не входит в зону."""
    assert point_in_delivery_zone(40.5, 60.5, SQUARE) is False
    assert point_in_delivery_zone(2.0, 0.0, SQUARE) is False


def test_geo_point_inside_zone():
    assert point_in_delivery_zone(0.0, 0.0, SQUARE) is True
    assert point_in_delivery_zone(0.5, -0.5, SQUARE) is True


def test_empty_zone_allows_all():
    assert point_in_delivery_zone(100.0, 100.0, None) is True
    assert point_in_delivery_zone(100.0, 100.0, []) is True
