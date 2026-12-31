# -*- coding: utf-8 -*-
"""Необязательный LLM-модуль для свободных вопросов (OpenAI-совместимый API).

Полностью бесплатные варианты: Google AI Studio (Gemini, бесплатный тариф),
Groq (бесплатный тариф), локальный Ollama. Задаётся тремя переменными:
LLM_BASE_URL, LLM_API_KEY, LLM_MODEL. Без них навык работает как
командный роутер и честно сообщает, что не понял команду.
"""

import os

import httpx

SYSTEM_PROMPT = (
    "Ты — голосовой агент Алисы для работы над проектами. "
    "Отвечай по-русски, кратко: 2–3 предложения, без markdown и списков."
)


def configured() -> bool:
    return all(os.environ.get(k) for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"))


async def complete(messages: list[dict], max_tokens: int = 2000) -> str | None:
    if not configured():
        return None
    payload = {
        "model": os.environ["LLM_MODEL"],
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.3,
    }
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            r = await client.post(
                os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions",
                json=payload,
                headers={"Authorization": "Bearer " + os.environ["LLM_API_KEY"]},
            )
        if r.status_code != 200:
            return None
        answer = r.json()["choices"][0]["message"]["content"].strip()
        return answer or None
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        return None


async def ask(question: str) -> str | None:
    if not question:
        return None
    return await complete(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
        max_tokens=300,
    )
