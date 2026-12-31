# -*- coding: utf-8 -*-
"""Адаптер для Yandex Cloud Functions (бесплатный грант/тариф).

Нужен, если навык должен работать 24/7, а Codespace выключен.
Точка входа: app.cloud.handler. Браузерные команды в Cloud Functions
не работают (нет Chromium) — для них используйте Codespaces.
"""

import asyncio
import json

from .alice import handle


def handler(event, context):
    body = event.get("body")
    if isinstance(body, str):
        body = json.loads(body)
    request = body or event
    session = request.get("session") or {}
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": {
            "response": asyncio.run(handle(request)),
            "session": {
                "session_id": session.get("session_id"),
                "message_id": session.get("message_id"),
                "user_id": session.get("user_id") or session.get("application_id"),
            },
            "version": request.get("version", "1.0"),
        },
        "isBase64Encoded": False,
    }
