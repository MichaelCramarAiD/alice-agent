# -*- coding: utf-8 -*-
"""Клиент Яндекс.Диска (REST API, бесплатный).

Токен берётся из переменной окружения YANDEX_DISK_TOKEN
(Codespaces Secret). Запись разрешена только в контур агента:
заметки — «Алиса/Агент», журнал — «Алиса/Обновления и тесты».
Удаление и перезапись канона не реализованы намеренно.
"""

import os
import posixpath

import httpx

API = "https://cloud-api.yandex.net/v1/disk"
AGENT_DIR = "Алиса/Агент"
NOTES_PATH = AGENT_DIR + "/notes.md"
PLAN_PATH = "Алиса/Проекты/projects_plan_free_stack.md"
JOURNAL_PATH = "Алиса/Обновления и тесты/journal.md"


class DiskError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _headers() -> dict:
    token = os.environ.get("YANDEX_DISK_TOKEN", "").strip()
    if not token:
        raise DiskError(
            "Токен Диска не задан. Добавьте секрет YANDEX_DISK_TOKEN "
            "в Codespaces и пересоздайте Codespace (инструкция в README)."
        )
    return {"Authorization": f"OAuth {token}"}


def safe_path(path: str) -> str:
    path = (path or "").strip()
    if path.startswith("disk:"):
        path = path[len("disk:"):]
    path = path.strip().strip("/")
    if not path:
        return "Алиса"
    parts = [p for p in path.split("/") if p not in ("", ".")]
    if ".." in parts or any("\\" in p or ":" in p for p in parts):
        raise DiskError("Недопустимый путь: «..», обратный слэш и «:» запрещены.")
    return "/".join(parts)


async def _api(method: str, endpoint: str, params: dict | None = None) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.request(method, API + endpoint, params=params, headers=_headers())
    if r.status_code == 404:
        raise DiskError(f"Не найдено на Диске: {params.get('path', endpoint)}", status=404)
    if r.status_code >= 400:
        raise DiskError(f"Диск ответил {r.status_code}: {r.text[:200]}", status=r.status_code)
    return r.json() if r.content else {}


async def ensure_folder(path: str) -> None:
    parts = safe_path(path).split("/")
    for i in range(1, len(parts) + 1):
        sub = "/".join(parts[:i])
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.put(API + "/resources", params={"path": sub}, headers=_headers())
        if r.status_code not in (201, 409):  # 409 — папка уже существует
            raise DiskError(f"Не удалось создать папку «{sub}»: {r.status_code}", status=r.status_code)


async def list_dir(path: str = "Алиса", limit: int = 20) -> list[dict]:
    data = await _api("GET", "/resources", {"path": safe_path(path), "limit": limit, "sort": "name"})
    items = (data.get("_embedded") or {}).get("items", [])
    return [{"name": i["name"], "type": i["type"], "size": i.get("size", 0)} for i in items]


async def read_text(path: str, max_chars: int = 4000) -> str:
    data = await _api("GET", "/resources/download", {"path": safe_path(path)})
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        r = await client.get(data["href"], headers=_headers())
    if r.status_code != 200:
        raise DiskError(f"Не удалось скачать файл: {r.status_code}", status=r.status_code)
    return r.text[:max_chars]


async def upload_text(path: str, text: str, overwrite: bool = True) -> None:
    path = safe_path(path)
    parent = posixpath.dirname(path)
    if parent:
        await ensure_folder(parent)
    data = await _api(
        "GET", "/resources/upload", {"path": path, "overwrite": str(overwrite).lower()}
    )
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        r = await client.put(data["href"], content=text.encode("utf-8"), headers=_headers())
    if r.status_code not in (201, 202):
        raise DiskError(f"Не удалось загрузить файл: {r.status_code}", status=r.status_code)


async def append_text(path: str, text: str) -> None:
    try:
        current = await read_text(path, max_chars=200_000)
    except DiskError as e:
        if e.status != 404:
            raise
        current = ""
    await upload_text(path, current + text)
