# -*- coding: utf-8 -*-
import asyncio

import pytest

from app import disk


def test_safe_path_strips_disk_prefix():
    assert disk.safe_path("disk:/Алиса/Проекты") == "Алиса/Проекты"
    assert disk.safe_path("/Алиса/") == "Алиса"
    assert disk.safe_path("") == "Алиса"


def test_safe_path_blocks_traversal():
    for bad in ("../etc", "Алиса/../../etc", "C:\\Users", "disk:../x"):
        with pytest.raises(disk.DiskError):
            disk.safe_path(bad)


def test_headers_require_token(monkeypatch):
    monkeypatch.delenv("YANDEX_DISK_TOKEN", raising=False)
    with pytest.raises(disk.DiskError, match="YANDEX_DISK_TOKEN"):
        disk._headers()


def test_headers_format(monkeypatch):
    monkeypatch.setenv("YANDEX_DISK_TOKEN", "test-token")
    assert disk._headers() == {"Authorization": "OAuth test-token"}


def test_append_creates_file_on_404(monkeypatch):
    uploaded = {}

    async def fake_read(path, max_chars=4000):
        raise disk.DiskError("Не найдено", status=404)

    async def fake_upload(path, text, overwrite=True):
        uploaded[path] = text

    monkeypatch.setattr(disk, "read_text", fake_read)
    monkeypatch.setattr(disk, "upload_text", fake_upload)
    asyncio.run(disk.append_text(disk.NOTES_PATH, "новая запись"))
    assert uploaded[disk.NOTES_PATH] == "новая запись"


def test_append_preserves_existing(monkeypatch):
    uploaded = {}

    async def fake_read(path, max_chars=4000):
        return "старое содержимое\n"

    async def fake_upload(path, text, overwrite=True):
        uploaded[path] = text

    monkeypatch.setattr(disk, "read_text", fake_read)
    monkeypatch.setattr(disk, "upload_text", fake_upload)
    asyncio.run(disk.append_text(disk.JOURNAL_PATH, "- новая строка\n"))
    assert uploaded[disk.JOURNAL_PATH] == "старое содержимое\n- новая строка\n"


def test_append_reraises_other_errors(monkeypatch):
    async def fake_read(path, max_chars=4000):
        raise disk.DiskError("Диск ответил 403", status=403)

    monkeypatch.setattr(disk, "read_text", fake_read)
    with pytest.raises(disk.DiskError, match="403"):
        asyncio.run(disk.append_text(disk.JOURNAL_PATH, "x"))
