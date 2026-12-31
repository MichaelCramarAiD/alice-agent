# -*- coding: utf-8 -*-
import asyncio

from app import builder, disk, orchestrator


def test_pick_skill_routes_apps():
    for task in ("создай приложение todo", "собери сайт визитку", "напиши скрипт парсер"):
        assert orchestrator.pick_skill(task) == "app-builder"
    assert orchestrator.pick_skill("какая столица Франции") == "general"


def test_load_skills_finds_canon():
    skills = orchestrator.load_skills()
    assert "app-builder" in skills
    assert "orchestration" in skills
    assert "self-improvement" in skills
    for name, text in skills.items():
        assert len(text.encode("utf-8")) <= 5120, f"{name} > 5 КБ"
        assert "Триггеры" in text or "триггеры" in text


def _isolate_runs(monkeypatch, tmp_path):
    monkeypatch.setattr(orchestrator, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(orchestrator, "LOG_PATH", tmp_path / "log.md")
    monkeypatch.setattr(orchestrator, "LESSONS_PATH", tmp_path / "lessons.md")


def test_run_task_app_success(monkeypatch, tmp_path):
    _isolate_runs(monkeypatch, tmp_path)

    async def fake_build(task, lessons=""):
        return {"dir": "workspace/app-x", "files": ["main.py"], "fixes": 0,
                "tests": {"passed": True, "output": "ok"}}

    async def fake_append(path, text):
        raise disk.DiskError("нет токена")

    monkeypatch.setattr(builder, "build", fake_build)
    monkeypatch.setattr(disk, "append_text", fake_append)
    summary = asyncio.run(orchestrator.run_task("создай приложение todo", source="test"))
    assert "workspace/app-x" in summary
    assert "тесты прошли" in summary
    assert (tmp_path / "log.md").exists()


def test_run_task_failure_writes_lesson(monkeypatch, tmp_path):
    _isolate_runs(monkeypatch, tmp_path)

    async def fake_build(task, lessons=""):
        raise builder.BuildError("LLM не настроен")

    monkeypatch.setattr(builder, "build", fake_build)
    result = asyncio.run(orchestrator.run_task("создай приложение todo"))
    assert "не выполнена" in result
    assert "LLM не настроен" in (tmp_path / "lessons.md").read_text(encoding="utf-8")


def test_run_task_general_without_llm(monkeypatch, tmp_path):
    _isolate_runs(monkeypatch, tmp_path)
    for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(key, raising=False)
    result = asyncio.run(orchestrator.run_task("расскажи анекдот"))
    assert "LLM не настроен" in result


def test_lessons_feed_next_build(monkeypatch, tmp_path):
    _isolate_runs(monkeypatch, tmp_path)
    (tmp_path / "lessons.md").write_text("- не использовать eval\n", encoding="utf-8")
    seen = {}

    async def fake_build(task, lessons=""):
        seen["lessons"] = lessons
        return {"dir": "workspace/app-x", "files": ["main.py"], "fixes": 0, "tests": None}

    monkeypatch.setattr(builder, "build", fake_build)
    asyncio.run(orchestrator.run_task("создай приложение todo"))
    assert "не использовать eval" in seen["lessons"]
