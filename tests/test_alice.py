# -*- coding: utf-8 -*-
import asyncio

import pytest

from app import alice, disk, jobs


def run(req):
    return asyncio.run(alice.handle(req))


def make(command, new=False, original=None):
    return {
        "session": {"new": new, "session_id": "s", "message_id": 0, "user_id": "u"},
        "request": {
            "command": command,
            "original_utterance": command if original is None else original,
        },
        "version": "1.0",
    }


def test_welcome_new_session():
    r = run(make("", new=True))
    assert "Агент проектов" in r["text"]
    assert r["end_session"] is False
    assert r["buttons"]


def test_help_lists_commands():
    text = run(make("помощь"))["text"].lower()
    for word in ("поиск", "файлы", "план", "журнал", "заметка", "браузер", "стоп"):
        assert word in text


def test_search_returns_link():
    r = run(make("поиск alice skills"))
    urls = [b.get("url", "") for b in r["buttons"]]
    assert any(u.startswith("https://yandex.ru/search/?text=alice") for u in urls)


def test_search_without_query_asks():
    assert "что искать" in run(make("поиск"))["text"].lower()


def test_stop_ends_session():
    assert run(make("стоп"))["end_session"] is True


def test_weather_link():
    r = run(make("погода"))
    assert any("pogoda" in b.get("url", "") for b in r["buttons"])


def test_files_without_token_is_honest(monkeypatch):
    monkeypatch.delenv("YANDEX_DISK_TOKEN", raising=False)
    r = run(make("файлы"))
    assert "YANDEX_DISK_TOKEN" in r["text"]


def test_files_listing(monkeypatch):
    async def fake_list(path="Алиса", limit=20):
        assert path == "Алиса/Проекты"
        return [{"name": "plan.md", "type": "file", "size": 10}]

    monkeypatch.setattr(disk, "list_dir", fake_list)
    r = run(make("файлы алиса/проекты", original="файлы Алиса/Проекты"))
    assert "plan.md" in r["text"]


def test_plan_reads_canonical_path(monkeypatch):
    seen = {}

    async def fake_read(path, max_chars=4000):
        seen["path"] = path
        return "# План проектов\nПроект 1 — конвейер навыков."

    monkeypatch.setattr(disk, "read_text", fake_read)
    r = run(make("план"))
    assert seen["path"] == disk.PLAN_PATH
    assert "План проектов" in r["text"]


def test_journal_appends_with_date(monkeypatch):
    captured = []

    async def fake_append(path, text):
        captured.append((path, text))

    monkeypatch.setattr(disk, "append_text", fake_append)
    r = run(make("журнал проверил тесты"))
    assert captured[0][0] == disk.JOURNAL_PATH
    assert "проверил тесты" in captured[0][1]
    assert "202" in captured[0][1]  # дата в записи
    assert "Записала" in r["text"]


def test_journal_without_text_asks():
    assert "что записать" in run(make("журнал"))["text"].lower()


def test_note_appends_to_agent_dir(monkeypatch):
    captured = []

    async def fake_append(path, text):
        captured.append((path, text))

    monkeypatch.setattr(disk, "append_text", fake_append)
    run(make("заметка купить молоко для теста"))
    assert captured[0][0] == disk.NOTES_PATH
    assert "купить молоко" in captured[0][1]


def test_disk_error_is_reported(monkeypatch):
    async def fake_read(path, max_chars=4000):
        raise disk.DiskError("Не найдено на Диске: план", status=404)

    monkeypatch.setattr(disk, "read_text", fake_read)
    assert "Не найдено" in run(make("план"))["text"]


def test_browser_error_is_reported():
    r = run(make("браузер http://localhost:8000"))
    assert "нельзя" in r["text"].lower()


def test_fallback_without_llm(monkeypatch):
    for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(key, raising=False)
    assert "помощь" in run(make("чепуха"))["text"].lower()


def test_text_within_protocol_limit():
    r = run(make("помощь"))
    assert len(r["text"]) <= 1024
    assert len(r["tts"]) <= 1024


def test_create_app_starts_background_job(monkeypatch):
    captured = {}

    def fake_start(task):
        captured["task"] = task
        return 7

    monkeypatch.setattr(jobs, "start", fake_start)
    r = run(make("создай приложение список задач"))
    assert captured["task"] == "создай приложение список задач"
    assert "№7" in r["text"]
    assert "статус" in r["text"].lower()
    assert r["end_session"] is False


def test_status_without_jobs(monkeypatch):
    monkeypatch.setattr(jobs, "_jobs", [])
    assert "не было" in run(make("статус"))["text"]


def test_status_running_and_done(monkeypatch):
    monkeypatch.setattr(jobs, "_jobs", [
        {"id": 1, "task": "создай приложение todo", "status": "running", "result": None}
    ])
    assert "выполняется" in run(make("статус"))["text"]
    monkeypatch.setattr(jobs, "_jobs", [
        {"id": 1, "task": "создай приложение todo", "status": "done",
         "result": "Приложение собрано: workspace/app-x"}
    ])
    assert "workspace/app-x" in run(make("статус"))["text"]
