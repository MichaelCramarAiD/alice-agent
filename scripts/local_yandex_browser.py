# -*- coding: utf-8 -*-
"""Мост к Яндекс.Браузеру — запускается на ВАШЕМ ПК, не в Codespaces.

Яндекс.Браузер построен на Chromium и поддерживает CDP (Chrome DevTools
Protocol). Скрипт запускает его с портом отладки 9222 и подключается
Playwright'ом: открывает страницу, печатает заголовок, делает скриншот.

Установка на ПК:  pip install playwright
Запуск:           python local_yandex_browser.py https://example.com

Чтобы агент в Codespaces управлял этим браузером, пробросьте порт
(например, ssh -R или ngrok) и задайте в Codespaces переменную
YANDEX_BROWSER_CDP=<адрес CDP>. Без туннеля скрипт работает локально.
"""

import os
import subprocess
import sys
from pathlib import Path

CANDIDATES = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Yandex/YandexBrowser/Application/browser.exe",
    Path("/Applications/Yandex.app/Contents/MacOS/Yandex"),
    Path("/usr/bin/yandex-browser"),
    Path("/usr/bin/yandex-browser-stable"),
]


def find_browser() -> str | None:
    custom = os.environ.get("YANDEX_BROWSER_PATH", "").strip()
    if custom and Path(custom).exists():
        return custom
    for candidate in CANDIDATES:
        if str(candidate) and candidate.exists():
            return str(candidate)
    return None


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "https://ya.ru"
    exe = find_browser()
    if not exe:
        print("Яндекс.Браузер не найден. Задайте YANDEX_BROWSER_PATH=<путь к browser.exe>.")
        return
    print(f"Запускаю Яндекс.Браузер с CDP на порту 9222: {exe}")
    subprocess.Popen([exe, "--remote-debugging-port=9222", url])
    input("Когда браузер откроется, нажмите Enter... ")

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp("http://localhost:9222")
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = context.pages[0] if context.pages else context.new_page()
        print("Заголовок:", page.title())
        page.screenshot(path="yandex_browser.png")
        print("Скриншот сохранён: yandex_browser.png")
        browser.close()  # отключение от CDP, сам браузер остаётся открытым


if __name__ == "__main__":
    main()
