# -*- coding: utf-8 -*-
import asyncio
import json

import pytest

from app import builder, llm


GOOD_FILES = {
    "files": {
        "main.py": "def add(a, b):\n    return a + b\n",
        "tests/test_app.py": (
            "from main import add\n\n"
            "def test_add():\n    assert add(1, 2) == 3\n"
        ),
        "README.md": "# demo\n",
    }
}


def test_safe_relpath_rejects_bad_paths():
    for bad in ("/etc/passwd", "../x", "a/../../b", "C:/x", ""):
        with pytest.raises(builder.BuildError):
            builder.safe_relpath(bad)
    assert builder.safe_relpath("src/main.py") == "src/main.py"


def test_parse_files_accepts_fenced_json():
    raw = "```json\n" + json.dumps(GOOD_FILES) + "\n```"
    files = builder._parse_files(raw)
    assert "main.py" in files


def test_parse_files_rejects_garbage():
    for bad in (None, "", "просто текст", '{"files": {}}', "{битый"):
        with pytest.raises(builder.BuildError):
            builder._parse_files(bad)


def _isolate_workspace(monkeypatch, tmp_path):
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    monkeypatch.setattr(builder, "WORKSPACE", tmp_path / "workspace")


def test_build_happy_path(monkeypatch, tmp_path):
    _isolate_workspace(monkeypatch, tmp_path)

    async def fake_complete(messages, max_tokens=2000):
        return json.dumps(GOOD_FILES)

    monkeypatch.setattr(llm, "complete", fake_complete)
    monkeypatch.setattr(builder, "run_tests", lambda d: {"passed": True, "output": "1 passed"})

    report = asyncio.run(builder.build("создай приложение калькулятор"))
    assert report["fixes"] == 0
    assert report["tests"]["passed"] is True
    assert report["dir"].startswith("workspace/app-")
    assert (tmp_path / report["dir"] / "main.py").exists()


def test_build_fix_loop(monkeypatch, tmp_path):
    _isolate_workspace(monkeypatch, tmp_path)
    calls = {"generate": 0}

    async def fake_complete(messages, max_tokens=2000):
        calls["generate"] += 1
        return json.dumps(GOOD_FILES)

    results = iter([{"passed": False, "output": "FAILED"}, {"passed": True, "output": "ok"}])
    monkeypatch.setattr(llm, "complete", fake_complete)
    monkeypatch.setattr(builder, "run_tests", lambda d: next(results))

    report = asyncio.run(builder.build("создай приложение калькулятор"))
    assert report["fixes"] == 1
    assert calls["generate"] == 2
    assert report["tests"]["passed"] is True


def test_build_stops_after_max_fixes(monkeypatch, tmp_path):
    _isolate_workspace(monkeypatch, tmp_path)

    async def fake_complete(messages, max_tokens=2000):
        return json.dumps(GOOD_FILES)

    monkeypatch.setattr(llm, "complete", fake_complete)
    monkeypatch.setattr(builder, "run_tests", lambda d: {"passed": False, "output": "FAILED"})

    report = asyncio.run(builder.build("создай приложение калькулятор"))
    assert report["fixes"] == builder.MAX_FIXES
    assert report["tests"]["passed"] is False


def test_build_without_llm_is_honest(monkeypatch, tmp_path):
    _isolate_workspace(monkeypatch, tmp_path)

    async def fake_complete(messages, max_tokens=2000):
        return None

    monkeypatch.setattr(llm, "complete", fake_complete)
    with pytest.raises(builder.BuildError, match="LLM не настроен"):
        asyncio.run(builder.build("создай приложение калькулятор"))
