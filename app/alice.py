# -*- coding: utf-8 -*-
"""Навык Алисы «Агент проектов» — вебхук для Яндекс.Диалогов.

Развитие стартового каркаса alice_skill.py: команды поиска и погоды сохранены,
добавлены Яндекс.Диск (файлы, план, журнал, заметки), браузер Playwright
и необязательный LLM для свободных вопросов.

Протокол: https://yandex.ru/dev/dialogs/alice/doc/protocol.html
"""

from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from . import browser, disk, jobs, llm

SKILL_NAME = "Агент проектов"
YO_SEARCH = "https://yandex.ru/search/?text={}"
YO_WEATHER = "https://yandex.ru/pogoda/?lat=54.7104&lon=20.4522"  # Калининград
KALININGRAD_TZ = timezone(timedelta(hours=2))
MAX_TEXT = 1000  # лимит протокола Алисы — 1024 символа

WELCOME_TEXT = (
    f"Привет! Это навык «{SKILL_NAME}». Я работаю с проектами: "
    "план и файлы на Яндекс.Диске, поиск и браузер. "
    "Скажите «помощь», чтобы узнать команды."
)

HELP_TEXT = (
    "Я умею: «создай приложение» и описание — автономная сборка с тестами; "
    "«статус» — результат задачи; "
    "«поиск» и запрос — поиск Яндекса; "
    "«файлы» или «диск» и папка — файлы Диска; "
    "«план» — план проектов; "
    "«журнал» и текст — запись в журнал; "
    "«заметка» и текст — заметка на Диск; "
    "«браузер» и адрес — открыть страницу; "
    "«погода»; «стоп» — завершить."
)


def _now() -> str:
    return datetime.now(KALININGRAD_TZ).strftime("%d.%m.%Y %H:%M")


def _button(title: str, url: str | None = None) -> dict:
    button = {"title": title[:40], "hide": url is None}
    if url:
        button["url"] = url
    return button


def _response(text: str, buttons: list | None = None, end: bool = False, tts: str | None = None) -> dict:
    resp = {
        "text": text[:MAX_TEXT],
        "tts": (tts or text)[:MAX_TEXT],
        "end_session": end,
    }
    if buttons:
        resp["buttons"] = buttons
    return resp


def _argument(original: str) -> str:
    parts = original.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


async def handle(request: dict) -> dict:
    """Главная точка входа: request — JSON Алисы, return — поле response."""
    req = request.get("request") or {}
    command = (req.get("command") or "").strip().lower()
    original = (req.get("original_utterance") or "").strip()
    is_new = bool((request.get("session") or {}).get("new"))

    if is_new and not command:
        return _response(WELCOME_TEXT, [_button("Помощь"), _button("План")])

    if command in ("привет", "здравствуй", "начать"):
        return _response(WELCOME_TEXT, [_button("Помощь")])

    if command in ("помощь", "что ты умеешь", "команды"):
        return _response(HELP_TEXT, [_button("План"), _button("Файлы"), _button("Стоп")])

    if command.startswith(("создай приложение", "собери приложение", "сделай приложение",
                           "создай сайт", "создай скрипт", "создай бот")):
        job_id = jobs.start(original)
        return _response(
            f"Запустила задачу №{job_id}: собираю приложение в Codespaces. "
            "Скажите «статус», чтобы проверить результат.",
            [_button("Статус"), _button("Помощь")],
        )

    if command.startswith("статус") or command in ("задача", "как задача"):
        job = jobs.latest()
        if job is None:
            return _response("Задач пока не было. Скажите «создай приложение» и описание.")
        if job["status"] == "running":
            return _response(f"Задача №{job['id']} ещё выполняется: {job['task'][:120]}.")
        return _response(f"Задача №{job['id']}: {job['result']}", [_button("План")])

    if command.startswith(("поиск", "найди", "поищи")):
        query = _argument(original)
        if not query:
            return _response("Скажите, что искать: например, «поиск погода Калининград».")
        url = YO_SEARCH.format(quote(query))
        return _response(
            f"Открыла поиск по запросу «{query}». Результаты — по ссылке.",
            [_button("Результаты", url), _button("Помощь")],
        )

    if command.startswith(("файлы", "диск")):
        path = _argument(original) or "Алиса"
        try:
            items = await disk.list_dir(path)
        except disk.DiskError as e:
            return _response(str(e), [_button("Помощь")])
        if not items:
            return _response(f"Папка «{path}» пуста.")
        lines = [
            f"{'[папка]' if i['type'] == 'dir' else '[файл]'} {i['name']}"
            for i in items[:15]
        ]
        return _response(
            f"Содержимое «{path}»:\n" + "\n".join(lines),
            [_button("План"), _button("Помощь")],
        )

    if command.startswith(("план", "проект")):
        try:
            text = await disk.read_text(disk.PLAN_PATH, max_chars=900)
        except disk.DiskError as e:
            return _response(str(e), [_button("Помощь")])
        return _response("План проектов (начало):\n" + text, [_button("Файлы"), _button("Помощь")])

    if command.startswith("журнал"):
        entry = _argument(original)
        if not entry:
            return _response("Что записать в журнал? Скажите: «журнал проверил тесты».")
        try:
            await disk.append_text(disk.JOURNAL_PATH, f"\n- {_now()} — {entry}\n")
        except disk.DiskError as e:
            return _response(str(e), [_button("Помощь")])
        return _response(f"Записала в журнал: «{entry}».", [_button("План")])

    if command.startswith(("заметка", "запиши")):
        note = _argument(original)
        if not note:
            return _response("Что записать? Скажите: «заметка проверить тесты навыка».")
        try:
            await disk.append_text(disk.NOTES_PATH, f"\n- {_now()} — {note}\n")
        except disk.DiskError as e:
            return _response(str(e), [_button("Помощь")])
        return _response("Записала заметку на Диск.", [_button("Файлы")])

    if command.startswith(("браузер", "открой", "сайт")):
        target = _argument(original)
        try:
            page = await browser.fetch_page(target)
        except browser.BrowserError as e:
            return _response(str(e), [_button("Помощь")])
        return _response(
            f"{page['title']}. {page['text']}",
            [_button("Открыть страницу", page["url"]), _button("Помощь")],
        )

    if "погод" in command:
        return _response(
            "Показываю погоду Калининграда. Ссылка — на экране.",
            [_button("Погода сейчас", YO_WEATHER)],
        )

    if command in ("стоп", "останови", "выйти", "пока", "отмена", "хайрум"):
        return _response("До встречи!", end=True)

    answer = await llm.ask(original or command)
    if answer:
        return _response(answer, [_button("Помощь")])
    return _response(
        "Не поняла команду. Скажите «помощь», чтобы посмотреть, что я умею.",
        [_button("Помощь")],
    )
