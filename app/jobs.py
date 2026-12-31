# -*- coding: utf-8 -*-
"""Фоновые задачи для Алисы: вебхук обязан ответить за секунды,
а сборка приложения занимает минуты — поэтому «создай приложение»
запускает задачу в фоне, «статус» показывает результат.
"""

import asyncio

from . import orchestrator

_jobs: list[dict] = []


def start(task: str) -> int:
    job = {"id": len(_jobs) + 1, "task": task, "status": "running", "result": None}

    async def _run():
        try:
            job["result"] = await orchestrator.run_task(task, source="alice")
            job["status"] = "done"
        except Exception as e:  # фоновая задача не должна ронять вебхук
            job["result"] = f"ошибка: {e}"
            job["status"] = "error"

    job["asyncio_task"] = asyncio.create_task(_run())
    _jobs.append(job)
    return job["id"]


def latest() -> dict | None:
    return _jobs[-1] if _jobs else None
