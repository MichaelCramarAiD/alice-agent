# -*- coding: utf-8 -*-
"""Браузерные задачи через Playwright (headless Chromium в Codespaces).

Установка: pip install playwright && python -m playwright install --with-deps chromium
(выполняется автоматически в devcontainer).
"""

import ipaddress
import os
from urllib.parse import urlparse


class BrowserError(Exception):
    pass


def normalize_url(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        raise BrowserError("Укажите адрес: например, «браузер example.com».")
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise BrowserError("Поддерживаются только адреса http и https.")
    host = parsed.hostname or ""
    if not host:
        raise BrowserError("Не удалось разобрать адрес страницы.")
    if host == "localhost" or host.endswith((".local", ".internal")):
        raise BrowserError("Внутренние адреса открывать нельзя.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return raw
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
        raise BrowserError("Внутренние адреса открывать нельзя.")
    return raw


async def fetch_page(url: str, max_chars: int = 500) -> dict:
    url = normalize_url(url)
    try:
        from playwright.async_api import async_playwright
    except ImportError as e:
        raise BrowserError(
            "Playwright не установлен. Выполните: python -m playwright install --with-deps chromium"
        ) from e
    try:
        cdp = os.environ.get("YANDEX_BROWSER_CDP", "").strip()
        async with async_playwright() as p:
            if cdp:
                # Яндекс.Браузер на ПК пользователя (Chromium, CDP-совместим),
                # доступный через туннель; см. scripts/local_yandex_browser.py
                browser = await p.chromium.connect_over_cdp(cdp)
                owns_browser = False
            else:
                browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
                owns_browser = True
            try:
                if cdp and browser.contexts:
                    context = browser.contexts[0]
                else:
                    context = await browser.new_context()
                page = await context.new_page()
                try:
                    await page.goto(url, timeout=20_000, wait_until="domcontentloaded")
                    title = (await page.title())[:120]
                    text = " ".join((await page.inner_text("body")).split())[:max_chars]
                    return {"url": url, "title": title or "Без заголовка", "text": text}
                finally:
                    await page.close()
            finally:
                if owns_browser:
                    await browser.close()
                else:
                    await browser.close()  # для CDP — отключение, браузер пользователя не закрывается
    except BrowserError:
        raise
    except Exception as e:
        raise BrowserError(f"Не удалось открыть страницу: {e}") from e
