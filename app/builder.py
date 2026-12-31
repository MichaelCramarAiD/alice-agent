# -*- coding: utf-8 -*-
"""Автономный сборщик приложений: LLM → файлы → pytest → починка (≤3 итераций).

Приложения создаются в workspace/<slug>/ внутри Codespace.
Лимит итераций и паттерн «план → код → тест → самопроверка» — из базы
знаний экосистемы (orchestration v5, projects_plan_free_stack.md).
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from . import llm

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT / "workspace"
MAX_FIXES = 3

SYSTEM_PROMPT = (
    "Ты автономный агент-сборщик приложений. Верни СТРОГО JSON вида "
    '{"files": {"относительный/путь": "содержимое файла"}} '
    "без пояснений и без markdown-ограждений. Требования: Python 3.12, "
    "минимум зависимостей (stdlib по возможности), точка входа main.py, "
    "краткий README.md и tests/test_app.py с 2–3 pytest-тестами без сети. "
    "Пути только относительные, без «..»."
)


class BuildError(Exception):
    pass


def safe_relpath(path: str) -> str:
    path = (path or "").strip().replace("\\", "/")
    parts = path.split("/")
    if not path or path.startswith("/") or ".." in parts or ":" in path:
        raise BuildError(f"Недопустимый путь файла: {path!r}")
    return path


def _parse_files(raw: str | None) -> dict:
    if not raw:
        raise BuildError(
            "LLM не настроен или не ответил. Задайте LLM_BASE_URL, LLM_API_KEY, "
            "LLM_MODEL (бесплатные варианты — в README)."
        )
    match = re.search(r"\{.*\}", raw.strip(), re.S)
    if not match:
        raise BuildError("LLM вернул ответ без JSON-файлов.")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as e:
        raise BuildError(f"LLM вернул битый JSON: {e}") from e
    files = data.get("files")
    if not isinstance(files, dict) or not files:
        raise BuildError("В ответе LLM нет непустого словаря files.")
    return {safe_relpath(k): str(v) for k, v in files.items()}


async def _generate(user_prompt: str) -> dict:
    raw = await llm.complete(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=4000,
    )
    return _parse_files(raw)


def _slug(task: str) -> str:
    return "app-" + hashlib.sha1(task.encode("utf-8")).hexdigest()[:8]


def write_app(app_dir: Path, files: dict) -> None:
    for rel, content in files.items():
        target = app_dir / safe_relpath(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def run_tests(app_dir: Path) -> dict | None:
    if not (app_dir / "tests").exists():
        return None
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "tests", "-q"],
            cwd=app_dir,
            capture_output=True,
            text=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        return {"passed": False, "output": "Тесты превысили лимит 180 секунд."}
    return {
        "passed": proc.returncode == 0,
        "output": (proc.stdout + proc.stderr)[-2000:],
    }


async def build(task: str, lessons: str = "") -> dict:
    app_dir = WORKSPACE / _slug(task)
    prompt = f"Задача: {task}\n"
    if lessons:
        prompt += f"Уроки прошлых прогонов (учти их):\n{lessons}\n"
    files = await _generate(prompt)
    write_app(app_dir, files)

    fixes = 0
    tests = run_tests(app_dir)
    while tests is not None and not tests["passed"] and fixes < MAX_FIXES:
        fixes += 1
        fix_prompt = (
            f"Задача: {task}\n"
            f"Текущие файлы: {json.dumps(files, ensure_ascii=False)[:12000]}\n"
            f"Ошибки тестов:\n{tests['output']}\n"
            "Верни исправленный ПОЛНЫЙ набор файлов в том же JSON-формате."
        )
        files = await _generate(fix_prompt)
        write_app(app_dir, files)
        tests = run_tests(app_dir)

    return {
        "dir": str(app_dir.relative_to(ROOT)),
        "files": sorted(files),
        "fixes": fixes,
        "tests": tests,
    }
