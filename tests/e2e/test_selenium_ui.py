"""Сквозные проверки GUI (Selenium). Запускать отдельно при живом сервере.

Требуется переменная окружения SITE_PUBLIC_URL, например:
  SITE_PUBLIC_URL=http://127.0.0.1:5000 pytest tests/e2e -v
"""

from __future__ import annotations

import os

import pytest

pytest.importorskip("selenium")

SITE_URL = os.environ.get("SITE_PUBLIC_URL", "").rstrip("/")


def _driver():
    from selenium import webdriver
    from selenium.webdriver.edge.options import Options as EdgeOptions

    options = EdgeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--window-size=1280,900")
    try:
        return webdriver.Edge(options=options)
    except Exception:
        from selenium.webdriver.chrome.options import Options as ChromeOptions

        chrome = ChromeOptions()
        chrome.add_argument("--headless=new")
        chrome.add_argument("--disable-gpu")
        chrome.add_argument("--no-sandbox")
        chrome.add_argument("--window-size=1280,900")
        return webdriver.Chrome(options=chrome)


@pytest.mark.skipif(not SITE_URL, reason="SITE_PUBLIC_URL не задан")
def test_home_and_catalog_open():
    driver = _driver()
    try:
        driver.get(SITE_URL + "/")
        assert "Зелёная полка" in driver.title or "Зелёная полка" in driver.page_source
        driver.get(SITE_URL + "/catalog")
        assert "каталог" in driver.page_source.lower() or "product" in driver.page_source.lower()
    finally:
        driver.quit()
