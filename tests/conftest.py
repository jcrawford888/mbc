import os
from types import SimpleNamespace

import pytest


@pytest.fixture(scope="function")
def clear_info():
    clear_text = "This is a secret message."
    infile_name = "mbctest_clear.txt"
    fh = open(infile_name, "w")
    fh.write(clear_text)
    fh.close()

    yield infile_name, clear_text

    os.unlink(infile_name)


@pytest.fixture(autouse=True)
def mock_book_request(monkeypatch):
    # Deterministic book used by all tests so they run offline.
    fake_book = (
        ("This is a secret message. " * 20)
        + ("THIS IS A SECRET MESSAGE. " * 20)
        + ("abcdefghijklmnopqrstuvwxyz " * 10)
        + ("ABCDEFGHIJKLMNOPQRSTUVWXYZ " * 10)
    )

    def _fake_get(*args, **kwargs):
        return SimpleNamespace(text=fake_book, raise_for_status=lambda: None)

    monkeypatch.setattr("mbc.mbc.requests.get", _fake_get)
