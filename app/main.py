# -*- coding: utf-8 -*-
"""Вебхук навыка Алисы для Codespaces.

Запуск: uvicorn app.main:app --host 0.0.0.0 --port 8000
Порт 8000 сделать Public — Codespaces выдаст HTTPS-адрес вида
https://<codespace>-8000.app.github.dev/alice для Яндекс.Диалогов.
"""

from fastapi import FastAPI, Request

from .alice import handle

app = FastAPI(title="alice-agent", version="1.0.0")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/alice")
async def alice_webhook(request: Request):
    payload = await request.json()
    session = payload.get("session") or {}
    return {
        "response": await handle(payload),
        "session": {
            "session_id": session.get("session_id"),
            "message_id": session.get("message_id"),
            "user_id": session.get("user_id") or session.get("application_id"),
        },
        "version": payload.get("version", "1.0"),
    }
