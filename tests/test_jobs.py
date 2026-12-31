# -*- coding: utf-8 -*-
import asyncio

from app import jobs, orchestrator


def test_job_lifecycle(monkeypatch):
    async def fake_run(task, source="cli"):
        return "готово: " + task

    monkeypatch.setattr(orchestrator, "run_task", fake_run)
    monkeypatch.setattr(jobs, "_jobs", [])

    async def scenario():
        job_id = jobs.start("создай приложение todo")
        job = jobs.latest()
        assert job["id"] == job_id
        assert job["status"] == "running"
        await job["asyncio_task"]
        assert job["status"] == "done"
        assert "готово" in job["result"]

    asyncio.run(scenario())


def test_job_error_is_captured(monkeypatch):
    async def fake_run(task, source="cli"):
        raise RuntimeError("взрыв")

    monkeypatch.setattr(orchestrator, "run_task", fake_run)
    monkeypatch.setattr(jobs, "_jobs", [])

    async def scenario():
        jobs.start("создай приложение todo")
        job = jobs.latest()
        await job["asyncio_task"]
        assert job["status"] == "error"
        assert "взрыв" in job["result"]

    asyncio.run(scenario())


def test_latest_without_jobs(monkeypatch):
    monkeypatch.setattr(jobs, "_jobs", [])
    assert jobs.latest() is None
