# -*- coding: utf-8 -*-
import pytest

from app import browser


def test_adds_https_scheme():
    assert browser.normalize_url("example.com") == "https://example.com"


def test_keeps_explicit_scheme():
    assert browser.normalize_url("http://example.com/x") == "http://example.com/x"


def test_empty_url_rejected():
    with pytest.raises(browser.BrowserError):
        browser.normalize_url("")


def test_non_http_scheme_rejected():
    for bad in ("ftp://example.com", "file:///etc/passwd"):
        with pytest.raises(browser.BrowserError):
            browser.normalize_url(bad)


def test_internal_hosts_rejected():
    for bad in (
        "http://localhost:8000",
        "http://127.0.0.1",
        "http://192.168.0.1",
        "http://10.0.0.5",
        "http://169.254.169.254",
        "http://service.internal",
    ):
        with pytest.raises(browser.BrowserError):
            browser.normalize_url(bad)
