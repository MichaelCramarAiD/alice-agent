# -*- coding: utf-8 -*-
"""Оркестратор: маршрут задачи → навык → фазы → ретро (журнал + уроки).

Паттерн Sequential с лимитом итераций — по базе знаний экосистемы
(«начинать с одного агента и Sequential», лимит 3–5).
Навыки лежат в skills/*/SKILL.md; карта модулей:
поиск/веб → browser, Диск → disk, код → builder, свободные вопросы → llm.

CLI: python -m app.orchestrator "создай приложение список задач"
"""

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import builder, disk, llm

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
RUNS_DIR = ROOT / "runs"
LESSONS_PATH = RUNS_DIR / "lessons.md"
LOG_PATH = RUNS_DIR / "log.md"
KALININGRAD_TZ = timezone(timedelta(hours=2))

APP_TRIGGERS = ("приложен", "сайт", "скрипт", "бот", "программ", "собери", "сделай")


def _now() -> str:
    return datetime.now(KALININGRAD_TZ).strftime("%d.%m.%Y %H:%M")


def load_skills() -> dict:
    skills = {}
    if SKILLS_DIR.exists():
        for f in sorted(SKILLS_DIR.glob("*/SKILL.md")):
            skills[f.parent.name] = f.read_text(encoding="utf-8")
    return skills


def pick_skill(task: str) -> str:
    t = (task or "").lower()
    if any(word in t for word in APP_TRIGGERS):
        return "app-builder"
    return "general"


def _lessons() -> str:
    if LESSONS_PATH.exists():
        return LESSONS_PATH.read_text(encoding="utf-8")[-1500:]
    return ""


def _append_local(path: Path, text: str) -> None:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(text)


async def _retro(task: str, result: str, source: str) -> None:
    line = f"\n- {_now()} [{source}] {task[:120]} → {result}\n"
    _append_local(LOG_PATH, line)
    try:
        await disk.append_text(disk.JOURNAL_PATH, line)
    except disk.DiskError:
        pass  # Диск недоступен — локальный журнал уже записан


async def run_task(task: str, source: str = "cli") -> str:
    skill = pick_skill(task)
    if skill == "app-builder":
        try:
            report = await builder.build(task, lessons=_lessons())
        except builder.BuildError as e:
            _append_local(LESSONS_PATH, f"\n- {_now()} — ошибка сборки: {e}\n")
            await _retro(task, f"ошибка: {e}", source)
            return f"Задача не выполнена: {e}"
        tests = report["tests"]
        if tests is None:
            status = "тестов нет"
        elif tests["passed"]:
            status = "тесты прошли"
        else:
            status = "тесты не прошли"
            _append_local(
                LESSONS_PATH,
                f"\n- {_now()} — {task[:80]}: тесты не прошли после {report['fixes']} исправлений\n",
            )
        summary = (
            f"Приложение собрано: {report['dir']} "
            f"({len(report['files'])} файлов, исправлений: {report['fixes']}, {status})."
        )
        await _retro(task, summary, source)
        return summary

    answer = await llm.ask(task)
    if answer is None:
        return (
            "LLM не настроен: задайте LLM_BASE_URL, LLM_API_KEY, LLM_MODEL "
            "(бесплатные варианты — в README)."
        )
    await _retro(task, "ответ LLM выдан", source)
    return answer


def main() -> None:
    task = " ".join(sys.argv[1:]).strip()
    if not task:
        print('Использование: python -m app.orchestrator "создай приложение список задач"')
        return
    print(asyncio.run(run_task(task)))


if __name__ == "__main__":
    main()
